"""Optional Playwright check for the four material failure experiments."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#failureLink")
    for mode in ("compression", "torsion", "thermal", "combustion"):
        if mode != "compression":
            page.select_option("#mode", mode)
        page.wait_for_function("(m)=>data && data.mode===m && !$('run').disabled", arg=mode)
        before = page.evaluate("$('view').toDataURL()")
        page.locator("#seek").fill(str(page.evaluate("data.frames.length-1")))
        assert page.evaluate("$('view').toDataURL()") != before
        page.click("#play")
        page.wait_for_function("index>0")
        page.click("#play")
    page.select_option("#material", "wood")
    page.click("#run")
    page.wait_for_function("data.params.material==='wood' && !$('run').disabled")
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
    print("PASS material failure modes viewer")
