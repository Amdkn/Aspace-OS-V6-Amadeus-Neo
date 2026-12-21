"""POST-MERGE TESTING inter-dépôts de GENESIS-SHF-001 (ADR 0035).

Vérifie ENSEMBLE les trois checkouts effectivement fusionnés de `release/genesis-shf-001`
(V6, AMF V3, Codex-ChatGPT-Web) — jamais trois suites isolées sur trois branches divergentes.

Chemins des checkouts : variables SHF_V6_RELEASE, SHF_AMF_RELEASE, SHF_CCW_RELEASE,
sinon `~/.aspace/worktrees/genesis-shf-001/{v6,amf,ccw}-release`.
    python shf/tests/test_post_merge_cross_repo.py -v
"""
import importlib.util
import inspect
import json
import os
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

BASE = Path.home() / ".aspace" / "worktrees" / "genesis-shf-001"
V6 = Path(os.environ.get("SHF_V6_RELEASE", BASE / "v6-release"))
AMF = Path(os.environ.get("SHF_AMF_RELEASE", BASE / "amf-release"))
CCW = Path(os.environ.get("SHF_CCW_RELEASE", BASE / "ccw-release"))
TARGET = "release/genesis-shf-001"
# Une PR candidate (pas encore fusionnée) se vérifie dans la composition sans être déclarée intégrée :
# SHF_CCW_TARGET=<branche de la PR> pointe le checkout CCW sur la tête de cette branche.
CCW_TARGET = os.environ.get("SHF_CCW_TARGET", TARGET)
TARGETS = {"v6": TARGET, "amf_v3": TARGET, "ccw": CCW_TARGET}
MANIFEST = V6 / "registry" / "shf_cross_repo_manifest_v6.json"
GATEWAY = AMF / "10_Tech_OS" / "machine_fabric" / "gateway"


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout.strip()


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, str(path))
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod  # dataclasses résolvent leur module via sys.modules
    spec.loader.exec_module(mod)
    return mod


class PostMergeCrossRepo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for repo in (V6, AMF, CCW):
            if not (repo / ".git").exists():
                raise unittest.SkipTest(f"checkout absent: {repo}")
        cls.heads = {k: git(r, "rev-parse", "HEAD") for k, r in (("v6", V6), ("amf_v3", AMF), ("ccw", CCW))}

    def test_01_checkouts_are_the_merged_integration_target(self):
        for key, repo in (("v6", V6), ("amf_v3", AMF), ("ccw", CCW)):
            tgt = TARGETS[key]
            git(repo, "fetch", "-q", "origin", f"+refs/heads/{tgt}:refs/remotes/origin/{tgt}")
            remote = git(repo, "rev-parse", f"refs/remotes/origin/{tgt}")
            self.assertEqual(self.heads[key], remote, f"{key}: le checkout n'est pas la cible fusionnée")
            self.assertEqual(git(repo, "status", "--porcelain"), "", f"{key}: checkout sale")

    def test_02_manifest_pins_exact_merged_shas(self):
        if not MANIFEST.is_file():
            self.skipTest("manifeste non encore généré dans ce checkout")
        m = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(m["schema"], "aspace.shf.cross-repo-manifest.v1")
        self.assertEqual(m["repos"]["amf_v3"]["merged_sha"], self.heads["amf_v3"], "amf_v3: SHA du manifeste ≠ cible")
        ccw = m["repos"]["ccw"]
        pinned = ccw["merged_sha"] if ccw.get("source_integrated") else ccw.get("source_head")
        self.assertEqual(pinned, self.heads["ccw"], "ccw: SHA du manifeste ≠ checkout vérifié")
        # V6 : le manifeste est commité dans V6, il épingle donc le parent fusionné (pas son propre commit).
        v6_pin = m["repos"]["v6"]["merged_sha"]
        self.assertEqual(subprocess.run(["git", "-C", str(V6), "merge-base", "--is-ancestor", v6_pin, "HEAD"]).returncode, 0)

    def test_03_v6_contracts_engine_and_adrs(self):
        sys.path.insert(0, str(V6))
        from shf import amf_neo_bridge, capacity_continuity  # noqa: F401
        from shf.capabilities import workspace_drift_radar
        self.assertEqual(workspace_drift_radar.CAPABILITY_ID, "amadeus.shf.workspace_drift_radar")
        for adr in ("0034", "0035"):
            files = list((V6 / "docs" / "adr").glob(f"{adr}-*.md"))
            self.assertEqual(len(files), 1, adr)
            self.assertIn("Statut : Proposée", files[0].read_text(encoding="utf-8").splitlines()[2])
        rc = subprocess.run([sys.executable, "ontology/build.py", "--check"], cwd=str(V6)).returncode
        self.assertEqual(rc, 0)

    def test_04_amf_router_and_four_harness_plugins_load_from_merged_tree(self):
        sys.path.insert(0, str(GATEWAY))
        sdk = load_module("plugin_sdk", GATEWAY / "plugin_sdk.py")
        sys.modules["plugin_sdk"] = sdk
        router = load_module("capability_router", GATEWAY / "capability_router.py")
        self.assertTrue(hasattr(router, "PolymorphicCapabilityRouter"))
        found = {}
        for path in sorted((GATEWAY / "plugins").glob("*_plugin.py")):
            mod = load_module(path.stem, path)
            for _, cls in inspect.getmembers(mod, inspect.isclass):
                if issubclass(cls, sdk.GatewayPlugin) and cls is not sdk.GatewayPlugin and cls.__module__ == path.stem:
                    found[path.stem] = cls().manifest()
        for expected in ("cli_anything_plugin", "agent_browser_plugin", "agent_desktop_plugin", "api_anything_plugin"):
            self.assertIn(expected, found, f"harness absent de l'arbre fusionné : {expected}")
            self.assertTrue(found[expected], expected)

    def test_05_ccw_broker_contracts_exported(self):
        src = (CCW / "src" / "adapters" / "sovereign-session-broker")
        text = "\n".join(p.read_text(encoding="utf-8") for p in src.glob("*.ts"))
        for symbol in ("export async function waitForCapabilityReady", "reconcileTurnEffect"):
            self.assertIn(symbol, text, symbol)
        chrome = (CCW / "launcher" / "electron" / "aspace-local-chrome.cjs").read_text(encoding="utf-8")
        self.assertIn('"ELECTRON_FALLBACK_FORBIDDEN"', chrome)

    def test_06_ccw_broker_tests_on_merged_tree(self):
        bun = shutil.which("bun")
        if not bun:
            self.skipTest("bun absent")
        p = subprocess.run([bun, "test", "tests/temporal-readiness.test.ts", "tests/shf-sovereign-chrome.test.ts"],
                           cwd=str(CCW), capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(p.returncode, 0, (p.stdout + p.stderr)[-1500:])
        node = shutil.which("node")
        if node:
            q = subprocess.run([node, "--test", "launcher/tests/local-chrome-cdp.test.cjs"],
                               cwd=str(CCW), capture_output=True, text=True, encoding="utf-8", errors="replace")
            self.assertEqual(q.returncode, 0, (q.stdout + q.stderr)[-1500:])

    def test_07_end_to_end_capability_invocation_over_merged_composition(self):
        """Invocation réelle : santé AMF live + radar sur les 3 checkouts fusionnés."""
        p = subprocess.run(
            [sys.executable, "-m", "shf.capabilities.workspace_drift_radar", "--manifest", "", "--target", TARGET,
             "--repo", f"v6={V6}", "--repo", f"amf_v3={AMF}", "--repo", f"ccw={CCW}"],
            cwd=str(V6), capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(p.returncode, 0, p.stderr[-800:])
        out = json.loads(p.stdout)
        repos = {r["name"]: r for r in out["repos"]}
        for key in ("v6", "amf_v3"):
            self.assertEqual(repos[key]["status"], "ALIGNED", repos[key])
        self.assertEqual(out["amf"]["status"], "HEALTHY", out["amf"])
        self.assertFalse(out["blocking_drift"], out["drift"])
        if CCW_TARGET == TARGET:
            self.assertEqual(repos["ccw"]["status"], "ALIGNED", repos["ccw"])
            self.assertEqual(out["verdict"], "ALIGNED")
        else:
            # Le radar doit signaler honnêtement la PR candidate comme non intégrée.
            self.assertEqual(repos["ccw"]["findings"], ["NOT_INTEGRATED_IN_TARGET"], repos["ccw"])


if __name__ == "__main__":
    unittest.main()
