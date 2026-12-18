"""Optional Playwright check for the brittle lattice viewer."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#brittleLink")
    page.wait_for_function("data && data.frames.length===51", timeout=60000)
    initial = page.evaluate("$('view').toDataURL()")
    page.locator("#seek").fill("50")
    assert page.evaluate("data.frames[50].broken.length > data.frames[0].broken.length")
    assert page.evaluate("$('view').toDataURL()") != initial
    page.locator("#heat").uncheck()
    page.locator("#twin").check()
    page.click("#wood")
    page.locator("#grain_angle").fill("45")
    page.locator("#speed").fill("0")
    page.click("#run")
    page.wait_for_function("data.params.speed===0 && !$('run').disabled", timeout=60000)
    assert page.evaluate("data.params.grain_angle===45 && data.params.strength_ratio===3")
    assert page.evaluate("data.frames[50].broken.length===data.frames[0].broken.length")
    page.click("#play")
    page.wait_for_function("index>0")
    page.click("#play")
    page.select_option("#loading", "pulse")
    assert page.locator("#speed").is_disabled()
    page.click("#run")
    page.wait_for_function("data.params.loading==='pulse' && !$('run').disabled", timeout=60000)
    assert page.evaluate("data.frames.length>51 && data.frames[1].time===0.004")
    page.click("#paper")
    page.wait_for_function("data && data.params.strength===0.075 && data.params.notch===0.22 && data.params.loading==='grips' && !$('run').disabled", timeout=60000)
    assert page.evaluate("data.frames[50].broken.length > data.frames[0].broken.length")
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
    print("PASS brittle lattice viewer")
