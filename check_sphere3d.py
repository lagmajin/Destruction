"""Optional browser check for the 3D sphere drop."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#sphere3dLink")
    page.wait_for_function("data && data.frames.length===41", timeout=60000)
    assert page.evaluate("data.frames[40].groups>1")
    before = page.evaluate("$('view').toDataURL()")
    page.locator("#seek").fill("40")
    assert page.evaluate("$('view').toDataURL()") != before
    page.select_option("#material", "ceramic")
    page.locator("#height").fill("0.1")
    page.click("#run")
    page.wait_for_function("data.params.material==='ceramic' && !$('run').disabled", timeout=60000)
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
    print("PASS 3D sphere viewer")
