"""Real browser upload, preview, export and reopen using a synthetic FITS set."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright,expect
from browser_smoke import wait_server,URL
from test_observations import science_bytes,master
from test_survey_masks import masked_fits


def main():
    output=Path("data/observations-browser")
    output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as temp, (output/"server.log").open("w") as log:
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
                page.goto(URL)
                page.get_by_role("link",name="Observations").click()
                page.locator("#science").set_input_files([
                    {"name":"later.fits","mimeType":"application/fits","buffer":science_bytes("2025-01-01T00:03:00")},
                    {"name":"earlier.fits","mimeType":"application/fits","buffer":science_bytes()}])
                page.locator("#mode").select_option("raw")
                for role,value in [("bias",10),("dark",1),("flat",2)]:
                    page.locator("#"+role).set_input_files({"name":role+".fits","mimeType":"application/fits","buffer":master(value)})
                page.locator("#ingest").click()
                expect(page.locator("#obs-status")).to_contain_text("Observation set saved",timeout=30000)
                expect(page.locator("#obs-title")).to_have_text("earlier.fits")
                expect(page.locator("#sequence tr")).to_have_count(2)
                page.wait_for_function("document.getElementById('frame-preview').naturalWidth > 0")
                page.locator("#frame-select").select_option("1")
                expect(page.locator("#obs-title")).to_have_text("later.fits")
                with page.expect_download() as downloaded:
                    page.locator("#download-frame").click()
                downloaded.value.save_as(output/"calibrated.fits")
                page.screenshot(path=str(output/"desktop.png"),full_page=True)
                selected=page.locator("#saved").input_value()
                page.reload()
                expect(page.locator("#saved option")).to_have_count(2)
                page.locator("#saved").select_option(selected)
                expect(page.locator("#obs-status")).to_have_text("Observation set loaded.")
                page.set_viewport_size({"width":390,"height":844})
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
                page.screenshot(path=str(output/"mobile.png"),full_page=True)
                page.locator("#mode").select_option("calibrated")
                page.locator("#science").set_input_files({"name":"masked.fits","mimeType":"application/fits","buffer":masked_fits()})
                page.locator("#ingest").click()
                expect(page.locator("#obs-title")).to_have_text("masked.fits",timeout=30000)
                expect(page.locator("#obs-status")).to_contain_text("Observation set saved")
                expect(page.locator("#invalid-pixels")).to_have_text("1")
                page.wait_for_function("document.getElementById('frame-preview').naturalWidth === 64")
                assert page.evaluate("""async () => {
                    const image=document.getElementById('frame-preview');
                    await image.decode();
                    const canvas=document.createElement('canvas');
                    canvas.width=64;canvas.height=64;
                    const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);
                    const pixel=ctx.getImageData(9,55,1,1).data;
                    return pixel[0]===255 && pixel[1]===40 && pixel[2]===120;
                }""")
                page.screenshot(path=str(output/"masked-mobile.png"),full_page=True)
                assert not errors,errors
                print("OBS_BROWSER_OK",{"frames":2,"errors":errors,"export":True,"reopen":True,"mobile":True,"mask_pixel_preview":True})
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__=="__main__":
    main()
