"""Vague 1 (ADR 0027, ADR 0031) : chaque passeport de la vague 1 a un brief STAP complet."""
import json, pathlib, unittest

ROOT = pathlib.Path(__file__).resolve().parents[3]
BRIEFS = json.loads((ROOT / "estate/stap/vague1.json").read_text())
MODULES = json.loads((ROOT / "registry/modules_v5.json").read_text())["modules"]
PRIMS = {p["id"] for p in json.loads((ROOT / "registry/primitives_v5.json").read_text())["primitives"]}
REQUIRED = ("key", "repo", "license", "chains", "primitives", "concept", "mission", "acceptance",
            "expected_files", "proof_command", "producer", "judge", "target_level", "depends_on")
ALLOWED_ROOTS = ("public/madinat/", "orchestration/", "estate/stap/")


class Vague1(unittest.TestCase):
    def test_every_wave1_passport_has_a_brief(self):
        want = {m["repo"] for m in MODULES if m.get("wave") == 1 and m["verdict"] == "passeport"}
        have = {b["repo"] for b in BRIEFS["briefs"]}
        self.assertEqual(want, have)

    def test_briefs_are_complete_and_match_the_registry(self):
        reg = {m["repo"]: m for m in MODULES}
        for b in BRIEFS["briefs"]:
            for f in REQUIRED:
                self.assertIn(f, b, (b["key"], f))
            m = reg[b["repo"]]
            self.assertEqual(b["license"], m["license"])
            self.assertEqual(b["license"], "MIT")
            self.assertEqual(sorted(b["chains"]), sorted(m["chains"]), b["key"])
            self.assertEqual(sorted(b["primitives"]), sorted(m["primitives"]), b["key"])
            self.assertTrue(set(b["primitives"]) <= PRIMS)

    def test_producer_never_judges_itself(self):
        prov = BRIEFS["providers"]
        for b in BRIEFS["briefs"]:
            self.assertNotEqual(prov[b["producer"]], prov[b["judge"]], b["key"])

    def test_files_stay_in_v6_working_areas(self):
        for b in BRIEFS["briefs"]:
            for f in b["expected_files"]:
                self.assertTrue(f.startswith(ALLOWED_ROOTS), (b["key"], f))

    def test_dependencies_exist_and_have_no_cycle(self):
        keys = {b["key"]: b for b in BRIEFS["briefs"]}
        seen = set()

        def walk(k, path):
            self.assertNotIn(k, path, f"cycle via {k}")
            for d in keys[k]["depends_on"]:
                self.assertIn(d, keys)
                walk(d, path | {k})
            seen.add(k)

        for k in keys:
            walk(k, frozenset())

    def test_common_prohibitions_cover_the_public_repo_rules(self):
        text = " ".join(BRIEFS["common"]["prohibitions"])
        for word in ("copier", "secret", "YouTube", "juger"):
            self.assertIn(word, text)


if __name__ == "__main__":
    unittest.main()
