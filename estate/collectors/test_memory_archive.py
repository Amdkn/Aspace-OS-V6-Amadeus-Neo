import hashlib
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from memory_archive import admit

class AdmissionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
    def receipt(self, pairs, **extra):
        z = self.root / "a.zip"
        with zipfile.ZipFile(z, "w") as f:
            for name, data in pairs:
                f.writestr(name, data)
        return dict(label="github-owner-repo", sha="a"*40, archive=z.name,
                    sha256=hashlib.sha256(z.read_bytes()).hexdigest(),
                    files=len(pairs), **extra)
    def test_replay_and_blob(self):
        data = b"memory"
        blob = hashlib.sha1(b"blob 6"+bytes([0])+data).hexdigest()
        r = self.receipt([("memory.md", data)], sources=[dict(path="memory.md",sha=blob,size=6)])
        a = admit(self.root,r)
        self.assertEqual(a,admit(self.root,r))
        self.assertEqual(a[0][0]["content_sha256"],hashlib.sha256(data).hexdigest())
    def test_known_git_empty_blob(self):
        r=self.receipt([("empty",b"")],sources=[dict(path="empty",sha="e69de29bb2d1d6434b8b29ae775ad8c2e48c5391",size=0)])
        self.assertEqual(len(admit(self.root,r)[0]),1)
    def test_hash_refusal(self):
        r = self.receipt([("a",b"x")]); r["sha256"]="0"*64
        with self.assertRaises(ValueError): admit(self.root,r)
    def test_traversal_refusal(self):
        r = self.receipt([("../escape",b"x")])
        with self.assertRaises(ValueError): admit(self.root,r)
    def test_blob_refusal(self):
        r = self.receipt([("a",b"x")],sources=[dict(path="a",sha="b"*40)])
        with self.assertRaises(ValueError): admit(self.root,r)
    def test_count_refusal(self):
        r = self.receipt([("a",b"x")]); r["files"]=2
        with self.assertRaises(ValueError): admit(self.root,r)
    def test_external_archive_refusal(self):
        r = self.receipt([("a",b"x")]); r["archive"]="../a.zip"
        with self.assertRaises(ValueError): admit(self.root,r)

