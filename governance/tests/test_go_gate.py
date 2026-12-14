"""ADR 0030 : ce qui demande un GO d'Amadeus n'est jamais fusionné seul."""
import os, re, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import go_gate  # noqa: E402

OWNER = "Amdkn"


def f(name, status="modified", patch=""):
    return {"filename": name, "status": status, "patch": patch}


def labeled(login, event="labeled", name="authority:s0"):
    return {"event": event, "label": {"name": name}, "actor": {"login": login}}


class Gate(unittest.TestCase):
    def rules_hit(self, files):
        return {h["rule"] for h in go_gate.verdict(files)["hits"]}

    def test_ordinary_pr_merges_without_asking(self):
        v = go_gate.verdict([f("docs/capacites/x.md", "added", "+texte"), f("journal/events/2026-12.jsonl", "modified", "+{}")])
        self.assertFalse(v["go_required"])
        self.assertTrue(v["may_auto_merge"])

    def test_deleting_durable_data(self):
        self.assertIn("G1", self.rules_hit([f("registry/modules_v5.json", "removed")]))
        self.assertIn("G1", self.rules_hit([f("docs/adr/0001-x.md", "removed")]))

    def test_destructive_migration(self):
        self.assertIn("G2", self.rules_hit([f("supabase/migrations/2027.sql", "added", "+DROP TABLE aspace_v6.mission;")]))
        self.assertIn("G2", self.rules_hit([f("supabase/migrations/2027.sql", "added", "+truncate aspace_v6.mission_event;")]))
        self.assertNotIn("G2", self.rules_hit([f("supabase/migrations/2027.sql", "added", "+drop trigger if exists t on x;")]))

    def test_workflow_that_closes_or_deletes(self):
        self.assertIn("G3", self.rules_hit([f(".github/workflows/x.yml", "added", "+  run: gh pr close 3")]))
        self.assertIn("G3", self.rules_hit([f(".github/workflows/x.yml", "added", '+  run: gh api -X DELETE "repos/r/git/refs/heads/b"')]))

    def test_secret(self):
        self.assertIn("G4", self.rules_hit([f("api/x.js", "added", "+const k = 'ghp_" + "a" * 30 + "'")]))

    def test_weakening_a_blocking_rule(self):
        self.assertIn("G5", self.rules_hit([f("governance/go_rules.json", "modified", "-x\n+y")]))
        self.assertIn("G5", self.rules_hit([f(".github/workflows/journal-integrity.yml", "removed")]))

    def test_ratifying_an_adr(self):
        patch = "-Date : 2026-12-13 · Statut : proposée, en attente de ratification par Amadeus\n+Date : 2026-12-13 · Statut : adoptée"
        self.assertIn("G6", self.rules_hit([f("docs/adr/0019-neuf-invariants-l0.md", "modified", patch)]))
        self.assertNotIn("G6", self.rules_hit([f("docs/adr/0031-x.md", "added", "+Date : 2026-12-14 · Statut : adoptée")]))

    def test_unreadable_diff_is_treated_as_go(self):
        self.assertIn("G2", self.rules_hit([{"filename": "supabase/migrations/big.sql", "status": "added"}]))

    def test_go_is_the_owner_label(self):
        files = [f("registry/modules_v5.json", "removed")]
        self.assertFalse(go_gate.verdict(files, [], OWNER)["may_auto_merge"])
        self.assertTrue(go_gate.verdict(files, [labeled(OWNER)], OWNER)["may_auto_merge"])
        self.assertFalse(go_gate.verdict(files, [labeled("un-agent")], OWNER)["may_auto_merge"])
        self.assertFalse(go_gate.verdict(files, [labeled(OWNER), labeled(OWNER, "unlabeled")], OWNER)["may_auto_merge"])

    def test_rules_match_the_ontology(self):
        import json
        with open(os.path.join(go_gate.HERE, "..", "ontology", "schema.json"), encoding="utf-8") as fh:
            actions = json.load(fh)["action_types"]
        self.assertFalse(actions["merge_pull_request"]["requires_go"])
        for name in ("close_pull_request", "delete_journal_or_registry_data", "destructive_migration", "ratify_adr", "spend"):
            self.assertTrue(actions[name]["requires_go"], name)

    def test_regexes_compile(self):
        for r in go_gate.load_rules()["rules"]:
            for k in ("added_line", "removed_line"):
                if k in r:
                    re.compile(r[k])


if __name__ == "__main__":
    unittest.main()
