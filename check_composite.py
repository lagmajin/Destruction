"""Optional browser check for the composite beam viewer."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#compositeLink")
    page.wait_for_function("data && data.frames.length===61")
    page.select_option("#layup", "plywood")
    page.locator("#interface").fill("0.2")
    page.click("#run")
    page.wait_for_function("data.params.layup==='plywood' && data.params.interface===0.2")
    page.locator("#seek").fill("20")
    assert "剥離" in page.locator("#stats").inner_text()
    assert page.evaluate("data.frames[20].broken.some(b=>b[1]==='interface')")
    page.click("#play")
    page.wait_for_function("index>20")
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
    print("PASS composite viewer")
