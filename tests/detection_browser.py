"""Browser upload, detect, review overlay and report download."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright,expect
from browser_smoke import wait_server,URL
from detection_fixture import CASES,make_sequence


def main():
    output=Path("data/detection-browser")
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as temp,(output/"server.log").open("w") as log:
        process=subprocess.Popen([sys.executable,"-m","uvicorn","asteroid_dynamics.api:app",
            "--host","127.0.0.1","--port","8000"],stdout=log,stderr=subprocess.STDOUT,
            env={**os.environ,"ASTEROID_OBSERVATIONS_DIR":temp})
        try:
            wait_server(process)
            with sync_playwright() as p:
                browser=p.chromium.launch()
                page=browser.new_page(viewport={"width":1440,"height":1080},accept_downloads=True)
                errors=[]
                page.on("pageerror",lambda e:errors.append(str(e)))
                page.goto(URL+"/observations")
                expect(page.locator("#detect")).to_be_disabled()
                inputs,_=make_sequence(CASES[0])
                page.locator("#science").set_input_files([
                    {"name":name,"mimeType":"application/fits","buffer":raw} for name,raw in inputs])
                page.locator("#ingest").click()
                expect(page.locator("#obs-status")).to_contain_text("Observation set saved",timeout=30000)
                expect(page.locator("#detect")).to_be_enabled()
                page.locator("#detect").click()
                expect(page.locator("#detect-status")).to_have_text("1 unverified candidate(s).",timeout=30000)
                expect(page.locator("#candidate-table tr")).to_have_count(1)
                expect(page.locator("#detection-diagnostics")).to_contain_text("Endpoint evaluations:")
                expect(page.locator("#track-table tr")).to_have_count(4)
                expect(page.locator("#candidate-overlay circle")).to_have_count(1)
                page.wait_for_function("document.getElementById('frame-preview').naturalWidth > 0")
                first=page.locator("#candidate-overlay circle").get_attribute("cx")
                page.locator("#frame-select").select_option("3")
                expect(page.locator("#obs-title")).to_have_text("frame3.fits")
                assert first!=page.locator("#candidate-overlay circle").get_attribute("cx")
                with page.expect_download() as downloaded:
                    page.locator("#export-detection").click()
                downloaded.value.save_as(output/"report.json")
                assert len(json.loads((output/"report.json").read_text())["candidates"])==1
                page.screenshot(path=str(output/"desktop.png"),full_page=True)
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),page.evaluate("({viewport:innerWidth,scroll:document.documentElement.scrollWidth,overflow:[...document.querySelectorAll(\"body *\")].filter(e=>e.getBoundingClientRect().right>innerWidth+1).slice(0,20).map(e=>[e.tagName,e.id,e.className])})")
                page.screenshot(path=str(output/"mobile.png"),full_page=True)
                assert not errors,errors
                print("DETECTION_BROWSER_OK",json.dumps({"candidates":1,"detections":4,"overlay":True,"export":True,"mobile":True,"errors":errors}))
                browser.close()
        finally:
            process.terminate();process.wait(timeout=10)


if __name__=="__main__":
    main()
