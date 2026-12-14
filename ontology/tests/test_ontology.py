"""ADR 0029 : l'ontologie V6 est un schéma ouvert, et le dépôt s'y projette sans incohérence."""
import copy, json, os, sys, unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import build  # noqa: E402

with open(os.path.join(os.path.dirname(HERE), "schema.json"), encoding="utf-8") as f:
    SCHEMA = json.load(f)


class Ontology(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inst = build.build()

    def test_repo_projects_cleanly(self):
        errs, _ = build.validate(self.inst, SCHEMA)
        self.assertEqual(errs, [])

    def test_three_layers(self):
        for layer in ("object_types", "link_types", "action_types"):
            self.assertTrue(SCHEMA[layer])

    def test_seven_assets_and_every_adr(self):
        self.assertEqual(len(self.inst["objects"]["asset"]), 7)
        adr_files = [f for f in os.listdir(os.path.join(build.ROOT, "docs", "adr")) if f[:4].isdigit()]
        self.assertEqual(len(self.inst["objects"]["adr"]), len(adr_files))

    def test_every_primitive_serves_an_asset(self):
        served = {l["from"] for l in self.inst["links"] if l["type"] == "primitive_serves_asset"}
        self.assertEqual(served, {p["id"] for p in self.inst["objects"]["primitive"]})

    def test_go_actions_belong_to_amadeus(self):
        for name, a in SCHEMA["action_types"].items():
            if a["requires_go"]:
                self.assertEqual(a["by"], ["amadeus"], name)
                self.assertIn("go", a["journal"], name)
        self.assertFalse(SCHEMA["action_types"]["merge_pull_request"]["requires_go"])

    def test_dangling_link_is_blocking(self):
        bad = copy.deepcopy(self.inst)
        bad["links"].append({"type": "primitive_serves_asset", "from": "primitive:P01", "to": "asset:inexistant"})
        errs, _ = build.validate(bad, SCHEMA)
        self.assertTrue(errs)

    def test_go_delegated_to_agent_is_blocking(self):
        schema = copy.deepcopy(SCHEMA)
        schema["action_types"]["spend"]["by"] = ["claude"]
        errs, _ = build.validate(self.inst, schema)
        self.assertTrue(any("GO" in e for e in errs))

    def test_projection_is_deterministic(self):
        self.assertEqual(build.dump(build.build()), build.dump(self.inst))

    def test_no_private_youtube_data(self):
        text = build.dump(self.inst)
        self.assertNotIn("youtube.com/watch", text)
        self.assertNotIn("@", text.replace("\"id\"", ""))


if __name__ == "__main__":
    unittest.main()
