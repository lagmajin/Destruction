"""Optional Playwright check for the hollow cross-section viewer."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    page.goto(base)
    page.click("#hollowLink")
    page.wait_for_function("data && data.frames.length === 61")
    page.click("#next")
    assert page.locator("#time").inner_text() == "0.03 s"
    page.locator("#seek").fill("60")
    assert "剛体" in page.locator("#stats").inner_text()
    page.locator("#thickness").fill("30")
    page.click("#run")
    page.wait_for_function("data.params.thickness === 30 && !$('run').disabled")
    assert page.evaluate("data.frames[60].broken.length") == 0
    page.locator("#thickness").fill("6")
    page.select_option("#kind", "bottle")
    page.locator("#angle").fill("90")
    page.click("#run")
    page.wait_for_function("data.params.thickness === 6 && data.params.kind === 'bottle' && !$('run').disabled")
    assert page.evaluate("data.frames[60].broken.length") > 0
    page.click("#play")
    page.wait_for_function("index > 0")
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
    print("PASS hollow viewer")
