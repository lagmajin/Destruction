"""Optional Playwright check for repeated impact playback."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#fatigueLink")
    page.wait_for_function("data && data.splits.length>0", timeout=60000)
    page.click("#next")
    assert page.evaluate("index>0")
    page.locator("#seek").fill(str(page.evaluate("data.frames.length-1")))
    assert page.evaluate("data.frames[index].pieces.length>1")
    page.locator("#fatigue").uncheck()
    page.click("#run")
    page.wait_for_function("data.params.fatigue===false && !$('run').disabled", timeout=60000)
    assert page.evaluate("data.splits.length===0 && data.contacts.length===5")
    page.click("#play")
    page.wait_for_function("index>0")
    page.click("#play")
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
    print("PASS repeated impact viewer")
