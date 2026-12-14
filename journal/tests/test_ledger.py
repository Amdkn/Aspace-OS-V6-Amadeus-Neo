"""ADR 0028 : le journal V6 est en ajout seul, chaîné, attribuable et sans donnée privée."""
import json, os, subprocess, sys, tempfile, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import ledger  # noqa: E402


class Ledger(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def add(self, **kw):
        base = dict(actor="claude", kind="note", subject="essai", payload={}, ts="2026-12-14T05:00:00Z")
        base.update(kw)
        return ledger.append(root=self.root, **base)

    def lines(self):
        with open(os.path.join(self.root, "2026-12.jsonl"), encoding="utf-8") as f:
            return f.read().splitlines()

    def write(self, lines):
        with open(os.path.join(self.root, "2026-12.jsonl"), "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")

    def test_repo_journal_is_intact(self):
        self.assertEqual(ledger.verify(), [])
        self.assertGreaterEqual(len(ledger.load()), 1)

    def test_chain(self):
        a = self.add()
        b = self.add(ts="2026-12-14T05:01:00Z")
        self.assertEqual(a["prev"], ledger.GENESIS)
        self.assertEqual(b["prev"], a["hash"])
        self.assertEqual(b["seq"], 2)
        self.assertEqual(ledger.verify(self.root), [])

    def test_edit_in_place_is_blocked(self):
        self.add()
        self.add(ts="2026-12-14T05:01:00Z")
        rows = self.lines()
        ev = json.loads(rows[0])
        ev["subject"] = "réécrit"
        rows[0] = ledger.canonical(ev)
        self.write(rows)
        errs = ledger.verify(self.root)
        self.assertTrue(any("empreinte fausse" in e for e in errs), errs)

    def test_removed_line_breaks_chain(self):
        self.add()
        self.add(ts="2026-12-14T05:01:00Z")
        self.add(ts="2026-12-14T05:02:00Z")
        rows = self.lines()
        self.write([rows[0], rows[2]])
        errs = ledger.verify(self.root)
        self.assertTrue(any("chaîne rompue" in e for e in errs), errs)

    def test_unknown_actor_or_kind_refused(self):
        with self.assertRaises(ValueError):
            self.add(actor="inconnu")
        with self.assertRaises(ValueError):
            self.add(kind="suppression")

    def test_private_data_refused(self):
        for payload in ({"url": "https://www.youtube.com/watch?v=abc"}, {"token": "x"},
                        {"note": "ghp_" + "a" * 30}, {"contact": "quelqu.un@example.org"}):
            with self.assertRaises(ValueError, msg=payload):
                self.add(payload=payload)

    def test_backdating_refused(self):
        self.add(ts="2026-12-14T05:00:00Z")
        with self.assertRaises(ValueError):
            self.add(ts="2026-12-14T04:00:00Z")

    def test_correction_cites_existing_hash(self):
        a = self.add()
        self.add(kind="correction", payload={"corrects": a["hash"], "note": "précision"}, ts="2026-12-14T05:01:00Z")
        with self.assertRaises(ValueError):
            self.add(kind="correction", payload={"corrects": "f" * 64}, ts="2026-12-14T05:02:00Z")
        self.assertEqual(ledger.verify(self.root), [])

    def test_report_is_not_blocking(self):
        self.add(kind="decision", subject="sans source")
        self.assertEqual(ledger.verify(self.root), [])
        self.assertTrue(any("invariant 2" in n for n in ledger.report(self.root)))


class AppendOnlyAgainstGit(unittest.TestCase):
    """Le contrôle de CI compare le journal à la branche de base."""

    def git(self, *args):
        subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = self.tmp.name
        self.events = os.path.join(self.repo, "journal", "events")
        self.git("init", "-q")
        self.git("config", "user.email", "ci@invalid")
        self.git("config", "user.name", "ci")
        self.old_root = ledger.ROOT
        ledger.ROOT = self.repo
        ledger.append("claude", "note", "un", {}, ts="2026-12-14T05:00:00Z", root=self.events)
        self.git("add", ".")
        self.git("commit", "-qm", "base")

    def tearDown(self):
        ledger.ROOT = self.old_root
        self.tmp.cleanup()

    def test_append_passes(self):
        ledger.append("claude", "note", "deux", {}, ts="2026-12-14T05:01:00Z", root=self.events)
        self.assertEqual(ledger.verify_append_only("HEAD", self.events), [])

    def test_rewrite_blocked(self):
        path = os.path.join(self.events, "2026-12.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write("")
        self.assertTrue(ledger.verify_append_only("HEAD", self.events))

    def test_delete_blocked(self):
        os.remove(os.path.join(self.events, "2026-12.jsonl"))
        self.assertTrue(ledger.verify_append_only("HEAD", self.events))


if __name__ == "__main__":
    unittest.main()
