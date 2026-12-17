"""Optional Playwright check for the 3D vessel viewer (requires MuJoCo)."""

import argparse

from playwright.sync_api import sync_playwright


def check(browser, base):
    page = browser.new_page(viewport={"width": 1100, "height": 800})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(base)
    page.click("#vessel3dLink")
    page.wait_for_function("data && data.frames.length===41", timeout=60000)
    assert page.evaluate("data.cells.length===60 && data.edges.length===108")
    with page.expect_download(timeout=60000) as download:
        page.click("#export")
    assert download.value.suggested_filename == "vessel-fracture.glb"
    with open(download.value.path(), "rb") as file:
        assert file.read(4) == b"glTF"
    page.locator("#view").scroll_into_view_if_needed()
    before = page.evaluate("$('view').toDataURL()")
    box = page.locator("#view").bounding_box()
    page.mouse.move(box["x"] + 100, box["y"] + 100)
    page.mouse.down()
    page.mouse.move(box["x"] + 200, box["y"] + 130, steps=5)
    page.mouse.up()
    assert page.evaluate("$('view').toDataURL()") != before
    page.locator("#seek").fill("20")
    assert page.evaluate("data.frames[20].broken.length>0")
    page.click("#reset")
    page.select_option("#kind", "bottle")
    page.locator("#thickness").fill("20")
    page.locator("#height").fill("180")
    page.locator("#azimuth").fill("90")
    page.select_option("#failure_model", "load")
    page.locator("#toughness").fill("0.5")
    page.click("#run")
    page.wait_for_function("data.params.kind==='bottle' && data.params.thickness===20 && data.params.height===180 && data.params.azimuth===90 && !$('run').disabled",
                           timeout=60000)
    assert page.evaluate("data.params.failure_model==='load' && data.frames[1].loads.length===108")
    page.locator("#showLoads").uncheck()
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
    print("PASS 3D vessel viewer")
