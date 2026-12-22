import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from memory_recall import recall, select_scope

class RecallTests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        self.root=Path(self.t.name)
        self.data=b"noise\nGO decision approved\nno match\n"
        self.z=self.root/"a.zip"
        with zipfile.ZipFile(self.z,"w") as z: z.writestr("handoff.md",self.data)
        self.r=dict(label="test",sha="a"*40,archive="a.zip",sha256=hashlib.sha256(self.z.read_bytes()).hexdigest(),files=1)
        self.rows=[dict(root_label="test",relpath="handoff.md",size=len(self.data),content_sha256=hashlib.sha256(self.data).hexdigest())]
    def test_recall(self):
        result=recall(self.root,[self.r],self.rows,"go decision",5)
        hit=result["hits"][0]
        self.assertEqual((hit["line"],hit["commit"],hit["excerpt"]),(2,"a"*40,"GO decision approved"))
        self.assertEqual(result,recall(self.root,[self.r],self.rows,"go decision",5))
    def test_no_match(self):
        self.assertEqual(recall(self.root,[self.r],self.rows,"go forbidden",5)["hits"],[])
    def test_tamper(self):
        self.z.write_bytes(b"bad")
        with self.assertRaises(ValueError): recall(self.root,[self.r],self.rows,"go",5)
    def test_bad_index(self):
        self.rows[0]["content_sha256"]="0"*64
        with self.assertRaises(ValueError): recall(self.root,[self.r],self.rows,"go",5)
    def test_unindexed_source(self):
        with self.assertRaises(ValueError): recall(self.root,[],self.rows,"go",5)
    def test_word_boundary(self):
        self.assertEqual(recall(self.root,[self.r],self.rows,"ecision",5)["hits"],[])
    def test_scope(self):
        self.assertEqual(select_scope([self.r],self.rows,["test"]),([self.r],self.rows))
        with self.assertRaises(ValueError): select_scope([self.r],self.rows,["unknown"])
    def test_blank_query(self):
        with self.assertRaises(ValueError): recall(self.root,[self.r],self.rows,"!",5)

