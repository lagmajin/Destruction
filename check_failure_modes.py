"""Optional Playwright check for the nine material failure experiments."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#failureLink")
    for mode in ("compression", "torsion", "thermal", "combustion", "blast", "penetration", "terrain", "flow", "seismic"):
        if mode != "compression":
            page.select_option("#mode", mode)
        page.wait_for_function("(m)=>data && data.mode===m && !$('run').disabled", arg=mode)
        before = page.evaluate("$('view').toDataURL()")
        page.locator("#seek").fill(str(page.evaluate("data.frames.length-1")))
        assert page.evaluate("$('view').toDataURL()") != before
        page.click("#play")
        page.wait_for_function("index>0")
        page.click("#play")
    page.select_option("#mode", "compression")
    page.wait_for_function("data && data.mode==='compression' && !$('run').disabled")
    page.select_option("#material", "stone")
    page.click("#run")
    page.wait_for_function("data.params.material==='stone' && !$('run').disabled")
    assert page.locator("#curve").is_visible()
    page.select_option("#mode", "torsion")
    page.wait_for_function("data && data.mode==='torsion' && !$('run').disabled")
    page.locator("#waist").fill("0.55")
    page.click("#run")
    page.wait_for_function("data.params.waist===0.55 && !$('run').disabled")
    page.select_option("#mode", "combustion")
    page.wait_for_function("data && data.mode==='combustion' && !$('run').disabled")
    page.select_option("#material", "wood")
    page.click("#run")
    page.wait_for_function("data.params.material==='wood' && !$('run').disabled")
    assert page.locator("#sectionView").is_visible()
    initial = page.evaluate("$('layers').toDataURL()")
    page.locator("#seek").fill("60")
    assert initial != page.evaluate("$('layers').toDataURL()")
    page.select_option("#mode", "thermal")
    page.wait_for_function("data && data.mode==='thermal' && !$('run').disabled")
    page.select_option("#direction", "heat")
    page.select_option("#surface", "left")
    page.click("#run")
    page.wait_for_function("data.params.direction==='heat' && data.params.surface==='left' && !$('run').disabled")
    page.locator("#stressView").check()
    assert not page.locator("#sectionView").is_visible()
    page.locator("#seek").fill("30")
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
