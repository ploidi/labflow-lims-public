"""Chromium end-to-end test against an isolated, seeded loopback demo."""
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from urllib.request import urlopen

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[1]

@unittest.skipUnless(sync_playwright and os.getenv("RUN_BROWSER_TESTS") == "1",
                     "Browser tests require Playwright and RUN_BROWSER_TESTS=1")
class BrowserTests(unittest.TestCase):
    def test_research_workflow(self):
        with tempfile.TemporaryDirectory() as temp:
            with socket.socket() as sock:
                sock.bind(("127.0.0.1",0))
                port = sock.getsockname()[1]
            server = subprocess.Popen([sys.executable, "demo.py", "--seed", "--database",
                                       str(Path(temp)/"demo.sqlite3"), "--port", str(port)],
                                      cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            url=f"http://127.0.0.1:{port}"
            try:
                for _ in range(80):
                    try:
                        with urlopen(url,timeout=1): break
                    except OSError: time.sleep(.1)
                else: self.fail("Demo server did not start")
                with sync_playwright() as pw:
                    browser=pw.chromium.launch()
                    page=browser.new_page(viewport={"width":1440,"height":960})
                    errors=[]
                    page.on("pageerror",lambda error: errors.append(str(error)))
                    page.goto(url)
                    expect(page.get_by_text("Total samples")).to_be_visible()
                    artifact=Path(os.environ.get("BROWSER_ARTIFACT_DIR",temp))
                    artifact.mkdir(parents=True,exist_ok=True)
                    page.screenshot(path=str(artifact/"dashboard.png"),full_page=True)
                    page.get_by_role("button",name="Register sample").click()
                    page.get_by_label("Sample code").fill("E2E-001")
                    page.get_by_label("Sample type").select_option("RNA")
                    page.get_by_label("Project").fill("Browser validation")
                    page.get_by_label("Notes").fill("<script>alert(1)</script>")
                    page.get_by_role("button",name="Save").click()
                    expect(page.get_by_role("status")).to_have_text("Record saved")
                    page.get_by_role("button",name="Samples",exact=True).click()
                    page.get_by_role("textbox",name="Search records").fill("E2E-001")
                    row=page.get_by_role("row").filter(has_text="E2E-001")
                    expect(row).to_contain_text("<script>alert(1)</script>")
                    row.get_by_role("combobox").select_option("processing")
                    expect(row.get_by_role("cell",name="processing",exact=True)).to_be_visible()
                    expect(page.get_by_role("textbox",name="Search records")).to_have_value("E2E-001")
                    page.get_by_role("button",name="Assays",exact=True).click()
                    page.get_by_role("button",name="Register assay").click()
                    page.get_by_role("combobox",name="Sample",exact=True).select_option(label="E2E-001")
                    page.get_by_label("Method").select_option("qPCR")
                    page.get_by_role("button",name="Save").click()
                    assay=page.get_by_role("row").filter(has_text="E2E-001")
                    expect(assay.get_by_role("cell",name="pending",exact=True)).to_be_visible()
                    page.get_by_role("button",name="Samples",exact=True).click()
                    row=page.get_by_role("row").filter(has_text="E2E-001")
                    row.get_by_role("combobox").select_option("analyzed")
                    expect(page.get_by_role("status")).to_contain_text("Complete or fail active assays")
                    page.get_by_role("button",name="Assays",exact=True).click()
                    assay=page.get_by_role("row").filter(has_text="E2E-001")
                    assay.get_by_role("combobox").select_option("running")
                    expect(assay.get_by_role("cell",name="running",exact=True)).to_be_visible()
                    assay.get_by_role("combobox").select_option("completed")
                    expect(assay.get_by_role("cell",name="completed",exact=True)).to_be_visible()
                    page.get_by_role("button",name="Samples",exact=True).click()
                    row=page.get_by_role("row").filter(has_text="E2E-001")
                    row.get_by_role("combobox").select_option("analyzed")
                    expect(row.get_by_role("cell",name="analyzed",exact=True)).to_be_visible()
                    page.get_by_role("button",name="RNA-seq analyses").click()
                    expect(page.get_by_role("heading",name="GSE52778")).to_be_visible()
                    expect(page.get_by_text("490",exact=True)).to_be_visible()
                    page.screenshot(path=str(artifact/"analysis.png"),full_page=True)
                    page.get_by_role("button",name="Import analysis").click()
                    page.get_by_label("Summary JSON").set_input_files(str(ROOT/"examples/verified_airway_summary.json"))
                    page.get_by_label("Provenance HTTPS URL").fill("https://example.org/duplicate")
                    page.get_by_role("button",name="Save").click()
                    expect(page.get_by_role("alert")).to_contain_text("already imported")
                    page.get_by_role("button",name="Cancel").click()
                    synthetic={"schema_version":1,"dataset":"SYNTHETIC-E2E","design":"~ group",
                               "contrast":"B_vs_A","scope":"Synthetic test fixture",
                               "samples":4,"genes_input":10,"genes_retained":8,"genes_adjusted":6,
                               "hits_up":1,"hits_down":1,"fdr_threshold":.05,"abs_lfc_threshold":1}
                    fixture=Path(temp)/"synthetic.json"
                    fixture.write_text(json.dumps(synthetic),encoding="utf-8")
                    page.get_by_role("button",name="Import analysis").click()
                    page.get_by_label("Summary JSON").set_input_files(str(fixture))
                    page.get_by_label("Provenance HTTPS URL").fill("https://example.org/synthetic")
                    page.get_by_role("button",name="Save").click()
                    expect(page.get_by_role("heading",name="SYNTHETIC-E2E")).to_be_visible()
                    page.get_by_role("button",name="Overview").click()
                    page.set_viewport_size({"width":390,"height":844})
                    expect(page.get_by_text("Total samples")).to_be_visible()
                    self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"),390)
                    page.screenshot(path=str(artifact/"mobile.png"),full_page=True)
                    self.assertEqual(errors,[])
                    browser.close()
            finally:
                server.terminate()
                server.wait(timeout=10)
