import importlib
import tempfile
from pathlib import Path
import unittest
from lab.store import Store
try:
    from fastapi.testclient import TestClient
except ImportError:
    TestClient=None

@unittest.skipIf(TestClient is None,"FastAPI dependencies unavailable")
class ApiTests(unittest.TestCase):
    def test_http_contract(self):
        module=importlib.import_module("lab.app")
        old=module.store
        with tempfile.TemporaryDirectory() as tmp:
            module.store=Store(Path(tmp)/"api.sqlite3")
            try:
                with TestClient(module.app) as client:
                    self.assertEqual(client.get("/").status_code,200)
                    self.assertIn("frame-ancestors",client.get("/").headers["content-security-policy"])
                    self.assertEqual(client.get("/",headers={"Host":"evil.example"}).status_code,400)
                    self.assertEqual(client.post("/api/samples",json={},headers={"Origin":"https://evil.example"}).status_code,403)
                    self.assertEqual(client.post("/api/samples",content="{}").status_code,415)
                    self.assertEqual(client.post("/api/samples",json={"data":"x"*100001}).status_code,413)
                    response=client.post("/api/samples",json={"code":"API-001","sample_type":"DNA","project":"CI"})
                    self.assertEqual(response.status_code,201)
                    ident=response.json()["id"]
                    self.assertEqual(client.post("/api/samples",json={"code":"API-001","sample_type":"DNA","project":"CI"}).status_code,409)
                    self.assertEqual(client.patch(f"/api/samples/{ident}/status",json={"status":"processing"}).status_code,200)
                    self.assertEqual(client.get("/api/dashboard").json()["samples"]["processing"],1)
            finally: module.store=old
