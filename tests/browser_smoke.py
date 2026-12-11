"""Browser integration smoke and offline UI behavior, with screenshots as evidence."""
import argparse
import csv
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time
from datetime import date
from urllib.request import urlopen

from playwright.sync_api import sync_playwright, expect
from asteroid_dynamics.prediction import predict_trajectory
from asteroid_dynamics.benchmark import SUN_GM

URL="http://127.0.0.1:8000"
OUTPUT=Path("data/web-smoke")


def fixture(request):
    r=150e6
    asteroid={"position_km":[r,0,1e7],"velocity_km_s":[0,math.sqrt(SUN_GM/r),2]}
    planets={str(k):{"position_km":[-2e8-k*1e8,1e8,1e7*k],
                     "velocity_km_s":[0,10,0]} for k in range(1,9)}
    return predict_trajectory(date.fromisoformat(request["initial_date_tdb"]),
                              request["horizon_days"],request["steps_per_day"],
                              asteroid,planets,{"kind":"synthetic_browser_fixture"},
                              request["target_number"])


def wait_server(process):
    for _ in range(60):
        if process.poll() is not None:
            raise RuntimeError("HTTP server exited")
        try:
            with urlopen(URL+"/health",timeout=1) as response:
                if response.status==200:
                    return
        except OSError:
            time.sleep(.5)
    raise RuntimeError("HTTP server unavailable")


def set_range(page, selector, value):
    page.locator(selector).evaluate("(el,v)=>{el.value=String(v);el.dispatchEvent(new Event('input',{bubbles:true}));}",value)


def offline(browser):
    context=browser.new_context(viewport={"width":1440,"height":1080},accept_downloads=True)
    page=context.new_page()
    errors,requests,external=[],[],[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.on("request",lambda req: external.append(req.url) if not req.url.startswith(URL) else None)
    failure=[None]
    def route(handler):
        req=handler.request.post_data_json
        requests.append(req)
        if failure[0] is not None:
            handler.fulfill(status=failure[0],json={"detail":"upstream error"})
        else:
            handler.fulfill(json=fixture(req))
    page.route("**/v1/propagate",route)
    page.goto(URL)
    expect(page.locator("#empty-view")).to_be_visible()
    page.locator("#asteroid").fill("not a known asteroid")
    page.locator("#run").click()
    expect(page.locator("#error")).to_contain_text("positive numbered asteroid")
    assert not requests
    page.locator("#asteroid").fill("Apophis")
    set_range(page,"#horizon",3)
    page.locator("#resolution").select_option("96")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("Prediction complete",timeout=30000)
    assert requests[-1]=={"target_number":"99942","initial_date_tdb":"2025-01-01","horizon_days":3,"steps_per_day":96}
    expect(page.locator("#sample-count")).to_have_text("4")
    expect(page.locator("#day")).to_be_enabled()
    expect(page.locator("#viewer-title")).to_contain_text("Apophis")
    expect(page.locator("#distance-chart polyline")).to_have_count(1)
    set_range(page,"#day",2)
    expect(page.locator("#sample-date")).to_have_text("2025-01-03")
    expect(page.locator("#chart-summary")).to_contain_text("Day 2:")
    page.locator("#play").click()
    expect(page.locator("#day-label")).to_have_text("Day 3",timeout=5000)
    expect(page.locator("#play")).to_have_text("Play",timeout=5000)
    before=page.locator("#orbit").evaluate("el=>el.toDataURL()")
    page.locator("#orbit").focus()
    page.keyboard.press("ArrowRight")
    after=page.locator("#orbit").evaluate("el=>el.toDataURL()")
    assert before!=after
    bounds=page.locator("#orbit").bounding_box()
    page.mouse.move(bounds["x"]+bounds["width"]*.45,bounds["y"]+bounds["height"]*.45)
    page.mouse.down()
    page.mouse.move(bounds["x"]+bounds["width"]*.65,bounds["y"]+bounds["height"]*.55,steps=5)
    page.mouse.up()
    assert after!=page.locator("#orbit").evaluate("el=>el.toDataURL()")
    scale=page.locator("#view-scale").inner_text()
    page.locator("#zoom-in").click()
    assert page.locator("#view-scale").inner_text()!=scale
    page.locator("#outer").check()
    expect(page.locator("#legend")).to_contain_text("Neptune")
    page.locator("#outer").uncheck()
    page.locator("#reset-view").click()
    with page.expect_download() as downloaded:
        page.locator("#export-json").click()
    downloaded.value.save_as(OUTPUT/"prediction.json")
    assert json.loads((OUTPUT/"prediction.json").read_text())["target_number"]=="99942"
    with page.expect_download() as downloaded:
        page.locator("#export-csv").click()
    downloaded.value.save_as(OUTPUT/"prediction.csv")
    with (OUTPUT/"prediction.csv").open() as stream:
        rows=list(csv.DictReader(stream))
    assert len(rows)==4 and rows[-1]["day"]=="3"
    page.screenshot(path=str(OUTPUT/"desktop.png"),full_page=True)
    page.locator("#asteroid").fill("123456")
    failure[0]=502
    page.locator("#run").click()
    expect(page.locator("#error")).to_contain_text("JPL Horizons")
    expect(page.locator("#export-json")).to_be_disabled()
    assert requests[-1]["target_number"]=="123456"
    failure[0]=422
    page.locator("#run").click()
    expect(page.locator("#error")).to_contain_text("Invalid date")
    failure[0]=429
    page.locator("#run").click()
    expect(page.locator("#error")).to_contain_text("busy")
    failure[0]=None
    page.locator("#resolution").select_option("4")
    page.locator("#run").click()
    expect(page.locator("#status")).to_contain_text("Prediction complete")
    expect(page.locator("#error")).to_be_hidden()
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    expect(page.locator("#orbit")).to_be_visible()
    page.screenshot(path=str(OUTPUT/"mobile.png"),full_page=True)
    assert not errors,errors
    assert not external,external
    print("BROWSER_OFFLINE",json.dumps({"requests":len(requests),"errors":errors,"external_requests":external,"desktop_mobile":True,"exports":True}))
    context.close()


def live(browser):
    context=browser.new_context(viewport={"width":1440,"height":1080})
    page=context.new_page()
    errors=[]
    page.on("pageerror",lambda e: errors.append(str(e)))
    page.goto(URL)
    page.locator("#asteroid").fill("Eros")
    set_range(page,"#horizon",2)
    with page.expect_response(lambda response:response.url.endswith("/v1/propagate"),timeout=180000) as pending:
        page.locator("#run").click()
    response=pending.value
    assert response.status==200,response.text()
    result=response.json()
    expect(page.locator("#status")).to_contain_text("Prediction complete",timeout=10000)
    expect(page.locator("#sample-count")).to_have_text("3")
    expect(page.locator("#viewer-title")).to_contain_text("433 Eros")
    expect(page.locator("#distance-chart polyline")).to_have_count(1)
    set_range(page,"#day",2)
    expect(page.locator("#sample-date")).to_have_text("2025-01-03")
    assert result["source"]["kind"]=="jpl_horizons" and len(result["source"]["snapshots"])==9
    assert len(result["samples"])==3 and result["samples"][-1]["day"]==2
    assert not errors,errors
    page.screenshot(path=str(OUTPUT/"live-desktop.png"),full_page=True)
    (OUTPUT/"live-prediction.json").write_text(json.dumps(result,indent=2))
    print("BROWSER_LIVE",json.dumps({"target":result["target_number"],"samples":3,
          "source_count":9,"final_date_tdb":result["samples"][-1]["date_tdb"],
          "minimum_distance_km":result["sampled_minimum"]["distance_km"],"errors":errors}))
    context.close()


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--live",action="store_true")
    args=parser.parse_args()
    OUTPUT.mkdir(parents=True,exist_ok=True)
    with (OUTPUT/"server.log").open("w") as log:
        process=subprocess.Popen([sys.executable,"-m","uvicorn","asteroid_dynamics.api:app",
                                  "--host","127.0.0.1","--port","8000"],
                                 stdout=log,stderr=subprocess.STDOUT,env=os.environ.copy())
        try:
            wait_server(process)
            with sync_playwright() as playwright:
                browser=playwright.chromium.launch()
                (live if args.live else offline)(browser)
                browser.close()
        finally:
            process.terminate()
            process.wait(timeout=10)


if __name__=="__main__":
    main()
