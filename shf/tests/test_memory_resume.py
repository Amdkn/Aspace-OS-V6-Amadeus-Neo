import gc
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from shf.continuity import ContinuityStore
from shf.capabilities.memory_resume import prepare, stage, resume

REFS={k:"a"*40 for k in ("main","memory","release","adr_review")}
class MemoryResumeTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        import gc
        self.addCleanup(gc.collect)
        self.p=Path(self.t.name)/"checkpoint.json"
        self.p.write_text(json.dumps({"commit":REFS["memory"],"session_reconciliation":{
            "schema":"genesis-session-reconciliation-v1","coverage":"excerpts only",
            "sources":[{"title":"Synthetic","url":"https://chatgpt.com/c/00000000-0000-0000-0000-000000000001","observed":"unverified claim","next":"review"}],
            "github_verified":REFS,"routing":{"P0":"review"}}}),encoding="utf-8")
        self.digest=hashlib.sha256(self.p.read_bytes()).hexdigest()
        self.store=ContinuityStore(Path(self.t.name)/"rehearsal.sqlite")
    def tearDown(self):
        gc.collect()  # native sqlite connection cycles must close before Windows temp cleanup
    def packet(self,refs=REFS,digest=None,mandate="m1"):
        return prepare(self.p,digest or self.digest,refs,mandate,"s1")
    def test_replay_cold(self):
        p,context=self.packet()
        self.assertEqual(stage(self.store,"m",p,"worker-a")["action"],"STAGED")
        reopened=ContinuityStore(self.store.db_path)
        self.assertEqual(resume(reopened,"m",p,context,"worker-b")["context"]["execution_authorized"],False)
        self.assertEqual(stage(reopened,"m",p,"worker-c")["action"],"REUSE")
        self.assertEqual(len(reopened.load_checkpoints("m")),1)
    def test_tamper(self):
        with self.assertRaises(ValueError): self.packet(digest="0"*64)
    def test_wrong_ref(self):
        with self.assertRaises(ValueError): self.packet(refs={**REFS,"release":"b"*40})
    def test_missing_ref(self):
        with self.assertRaises(ValueError): self.packet(refs={"main":"a"*40})
    def test_mandate_drift(self):
        p,c=self.packet(); stage(self.store,"m",p,"a")
        q,d=self.packet(mandate="m2")
        with self.assertRaises(ValueError): resume(self.store,"m",q,d,"b")
    def test_missing_stage(self):
        p,c=self.packet()
        with self.assertRaises(ValueError): resume(self.store,"m",p,c,"b")
    def test_no_payload_leak(self):
        p,c=self.packet()
        self.assertNotIn("unverified claim",json.dumps(p))
        self.assertEqual(c["sources"][0]["observed"],"unverified claim")


