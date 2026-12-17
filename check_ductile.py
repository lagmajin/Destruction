"""Optional browser check for the ductile plate viewer."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#ductileLink")
    page.wait_for_function("data && data.frames.length===61")
    page.locator("#yield_strain").fill("0.15")
    page.click("#run")
    page.wait_for_function("data.params.yield_strain===0.15 && !$('run').disabled")
    page.locator("#seek").fill("60")
    assert "除荷後" in page.locator("#stats").inner_text()
    assert page.evaluate("data.frames[60].plastic.some(v=>v>0)")
    page.click("#prev")
    assert page.locator("#time").inner_text() == "1.97 s"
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
    print("PASS ductile viewer")
