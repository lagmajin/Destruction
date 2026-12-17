"""Optional browser check for progressive structural failure."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#structureLink")
    page.wait_for_function("data && data.frames.length===61")
    page.locator("#seek").fill("60")
    assert page.evaluate("data.stages.length>2")
    page.select_option("#kind", "bridge")
    page.select_option("#loss", "support")
    page.click("#run")
    page.wait_for_function("data.params.kind==='bridge' && data.params.loss==='support'")
    assert page.evaluate("data.stages.some(s=>s.released.length>0)")
    page.click("#play")
    page.wait_for_function("index>0 && index<60")
    page.click("#play")
    page.select_option("#mode", "dynamic")
    page.click("#run")
    page.wait_for_function("data.params.mode==='dynamic' && !$('run').disabled", timeout=60000)
    assert page.evaluate("data.frames.length===91 && data.events.length>0")
    page.locator("#seek").fill("90")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        check(browser, f"http://127.0.0.1:{args.port}")
        browser.close()
    print("PASS structure viewer")
