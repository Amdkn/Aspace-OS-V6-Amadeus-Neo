"""ADR 0026: every V5 primitive kept in V6 is a contract tied to one sovereign asset, with its proof."""
import json, os, re, unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
ASSETS = {"constitution", "workgraph", "memory_fabric", "holon_registry", "capability_bridge", "execution_engine", "evidence_engine"}
STATUSES = {"présent", "contrat", "à porter"}
HOLDERS = {"antigravity", "muse", "dot", "claude"}
KEYS = {"id", "name", "value", "source_v5", "asset", "v6_status", "v6_refs", "integration", "holder"}

def load():
    with open(os.path.join(ROOT, "registry", "primitives_v5.json"), encoding="utf-8") as f:
        return json.load(f)

class PrimitivesV5(unittest.TestCase):
    def setUp(self):
        self.reg = load()
        self.items = self.reg["primitives"]

    def test_header(self):
        self.assertEqual(self.reg["schema"], "aspace.v6.primitives-v5.v1")
        self.assertRegex(self.reg["source_revision"], r"^[0-9a-f]{7,40}$")

    def test_fields_and_vocabularies(self):
        ids = [p["id"] for p in self.items]
        self.assertEqual(len(ids), len(set(ids)), "duplicate id")
        for p in self.items:
            self.assertEqual(set(p), KEYS, p.get("id"))
            self.assertRegex(p["id"], r"^P\d{2}$")
            self.assertIn(p["asset"], ASSETS, p["id"])
            self.assertIn(p["v6_status"], STATUSES, p["id"])
            self.assertIn(p["holder"], HOLDERS, p["id"])
            self.assertTrue(p["source_v5"].startswith("Amdkn/Aspace_OS_V5@" + self.reg["source_revision"] + ":"), p["id"])
            for k in ("name", "value", "integration"):
                self.assertTrue(p[k].strip(), (p["id"], k))

    def test_proof_exists(self):
        for p in self.items:
            if p["v6_status"] in ("présent", "contrat"):
                self.assertTrue(p["v6_refs"], f"{p['id']} is {p['v6_status']} without a V6 reference")
            for ref in p["v6_refs"]:
                self.assertTrue(os.path.exists(os.path.join(ROOT, ref)), f"{p['id']}: {ref} missing")

    def test_no_vendored_v5(self):
        """No V5 module enters V6 as a copy: no submodule file, no V5 Forkable or Factory tree."""
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".gitmodules")))
        for top in ("01_Forkable", "02_Factory"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, top)), top)

    def test_doc_lists_every_primitive(self):
        with open(os.path.join(ROOT, "docs", "capacites", "primitives-v5.md"), encoding="utf-8") as f:
            doc = f.read()
        for p in self.items:
            self.assertRegex(doc, r"\| " + re.escape(p["id"]) + r" \|", p["id"])

if __name__ == "__main__":
    unittest.main()
