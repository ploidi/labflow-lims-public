import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import os
from pathlib import Path
import tempfile
import unittest
from lab.store import Store, LabError
from lab.routes import dispatch

SUMMARY = json.loads((Path(__file__).resolve().parents[1] / "examples/verified_airway_summary.json").read_text(encoding="utf-8"))
SOURCE = "https://github.com/ploidi/Airway-RNAseq/actions/runs/51968009221"

class StoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.store = Store(Path(self.tmp.name) / "lab.sqlite3")
        self.store.init()
    def sample(self, code="TEST-001"):
        return self.store.create_sample({"code":code,"sample_type":"RNA","project":"Test"})
    def test_duplicate_sample(self):
        self.sample()
        with self.assertRaises(LabError) as e: self.sample()
        self.assertEqual(e.exception.status,409)
    def test_sample_transition(self):
        s=self.sample()
        with self.assertRaises(LabError): self.store.sample_status(s["id"],"analyzed")
        self.store.sample_status(s["id"],"processing")
        with self.assertRaisesRegex(LabError,"completed assay"): self.store.sample_status(s["id"],"analyzed")
        a=self.store.create_assay({"sample_id":s["id"],"method":"qPCR"})
        self.store.assay_status(a["id"],"running")
        self.store.assay_status(a["id"],"completed")
        self.assertEqual(self.store.sample_status(s["id"],"analyzed")["status"],"analyzed")
        with self.assertRaises(LabError): self.store.create_assay({"sample_id":s["id"],"method":"qPCR"})
    def test_archive_blocked_until_assay_finishes(self):
        s=self.sample()
        a=self.store.create_assay({"sample_id":s["id"],"method":"qPCR"})
        with self.assertRaises(LabError): self.store.sample_status(s["id"],"archived")
        with self.assertRaisesRegex(LabError,"processing"): self.store.assay_status(a["id"],"running")
        self.store.sample_status(s["id"],"processing")
        self.store.assay_status(a["id"],"running")
        with self.assertRaisesRegex(LabError,"active assays"): self.store.sample_status(s["id"],"analyzed")
        self.store.assay_status(a["id"],"completed")
        self.store.sample_status(s["id"],"archived")
        with self.assertRaises(LabError): self.store.create_assay({"sample_id":s["id"],"method":"qPCR"})
    def test_analysis_validation_and_duplicate(self):
        payload={"summary":SUMMARY,"source_url":SOURCE}
        self.assertEqual(self.store.import_analysis(payload)["summary"]["hits_up"],490)
        with self.assertRaises(LabError): self.store.import_analysis(payload)
        with self.assertRaises(LabError): self.store.import_analysis({"summary":dict(SUMMARY,hits_down=999999),"source_url":SOURCE})
        with self.assertRaises(LabError): self.store.import_analysis({"summary":SUMMARY,"source_url":"javascript:alert(1)"})
    def test_invalid_inputs(self):
        for kind in [[],None,"unknown"]:
            with self.assertRaises(LabError): self.store.create_sample({"code":"TEST","sample_type":kind,"project":"Test"})
    def test_invalid_summary_bounds_and_url(self):
        for changed in (dict(SUMMARY,samples=2**60),dict(SUMMARY,fdr_threshold=10**400),dict(SUMMARY,hits_up=True)):
            with self.assertRaises(LabError): self.store.import_analysis({"summary":changed,"source_url":SOURCE})
        for url in ("https://example.org:99999/a","https://user:pass@example.org","https://example.org/a b"):
            with self.assertRaises(LabError): self.store.import_analysis({"summary":SUMMARY,"source_url":url})
    def test_concurrent_archive_or_create(self):
        s=self.sample()
        barrier=Barrier(2)
        def create():
            barrier.wait()
            try: self.store.create_assay({"sample_id":s["id"],"method":"qPCR"}); return True
            except LabError: return False
        def archive():
            barrier.wait()
            try: self.store.sample_status(s["id"],"archived"); return True
            except LabError: return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            a,b=pool.submit(create),pool.submit(archive)
            self.assertNotEqual(a.result(),b.result())
    def test_dashboard_audit(self):
        self.sample()
        d=dispatch(self.store,"GET","/api/dashboard")
        self.assertEqual(d["samples"]["received"],1)
        self.assertEqual(d["recent_activity"][0]["event"],"sample.created")
        with self.assertRaises(LabError): dispatch(self.store,"GET","/api/nope")
    def test_seed(self):
        self.store.seed(Path(__file__).resolve().parents[1]/"examples/verified_airway_summary.json")
        self.assertEqual(len(self.store.list_samples()),6)
        self.assertEqual(len(self.store.list_assays()),5)
        self.assertEqual(len(self.store.list_analyses()),1)
        with self.assertRaises(LabError): self.store.seed("unused")

@unittest.skipUnless(os.getenv("TEST_POSTGRES_URL"),"PostgreSQL CI service not configured")
class PostgresTests(unittest.TestCase):
    def test_roundtrip(self):
        from uuid import uuid4
        store=Store(os.environ["TEST_POSTGRES_URL"])
        store.init()
        s=store.create_sample({"code":"PG-"+uuid4().hex[:12],"sample_type":"RNA","project":"CI"})
        a=store.create_assay({"sample_id":s["id"],"method":"qPCR"})
        with self.assertRaises(LabError): store.sample_status(s["id"],"archived")
        store.assay_status(a["id"],"failed")
        self.assertEqual(store.sample_status(s["id"],"archived")["status"],"archived")
        self.assertTrue(any(r["id"]==s["id"] for r in store.list_samples()))

if __name__=="__main__": unittest.main()
