"""Every V5 submodule has exactly one V6 verdict, and no code enters V6 without a clean licence.

Run: python3 -I registry/tests/test_modules_v5.py -v
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
REG = json.loads((ROOT / "registry/modules_v5.json").read_text(encoding="utf-8"))
PRIMS = {p["id"] for p in json.loads((ROOT / "registry/primitives_v5.json").read_text(encoding="utf-8"))["primitives"]}
ASSETS = {"constitution", "workgraph", "memory_fabric", "holon_registry", "capability_bridge", "execution_engine", "evidence_engine"}
PERMISSIVE = {"MIT", "Apache-2.0", "BSD-3-Clause", "BSD-2-Clause"}


def gitmodules_repos():
    repos = set()
    for line in (ROOT / REG["gitmodules"]).read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        _path, url = line.split("\t")
        repos.add(url.replace("https://github.com/", "").removesuffix(".git"))
    return repos


class ModulesV5(unittest.TestCase):
    def test_every_submodule_has_one_verdict(self):
        listed = [m["repo"] for m in REG["modules"]]
        self.assertEqual(len(listed), len(set(listed)), "duplicate repo")
        self.assertEqual(set(listed), gitmodules_repos())

    def test_vocabularies(self):
        for m in REG["modules"]:
            with self.subTest(m["repo"]):
                self.assertIn(m["verdict"], REG["verdicts"])
                self.assertIn(m["asset"], ASSETS)
                self.assertIn(m["wave"], (1, 2, 3))
                self.assertTrue(set(m["primitives"]) <= PRIMS, m["primitives"])
                self.assertTrue({str(c) for c in m["chains"]} <= set(REG["chains"]))
                self.assertTrue(m["reason"].strip())

    def test_code_enters_only_with_a_permissive_licence(self):
        for m in REG["modules"]:
            if m["verdict"] == "passeport":
                with self.subTest(m["repo"]):
                    self.assertIn(m["license"], PERMISSIVE)

    def test_no_submodule_comes_back(self):
        self.assertFalse((ROOT / ".gitmodules").exists())

    def test_every_atelier_chain_is_served(self):
        served = {str(c) for m in REG["modules"] for c in m["chains"]}
        self.assertEqual(served, set(REG["chains"]))


if __name__ == "__main__":
    unittest.main()
