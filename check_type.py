"""Exercise the embedded editor and verify exported transparent PNG frames."""

import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from playwright.sync_api import sync_playwright


def check(page, folder):
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    page.set_content(Path("replay.html").read_text())
    page.click("#typeTab")
    view = page.frame_locator("#typeFrame")
    view.locator("#word").fill("時空 O")
    view.locator("#alpha").check()
    view.locator("#origin canvas").click(position={"x": 80, "y": 100})
    frame = page.frames[-1]
    assert frame.evaluate("ox!==640 && oy!==360")
    assert frame.evaluate("""()=>{
        draw(0);const a=screenCanvas.toDataURL();
        draw(49);const b=screenCanvas.toDataURL();
        draw(0);return a!==b && screenCanvas.toDataURL()===a
          && ctx.getImageData(0,0,1,1).data[3]===0;
    }""")
    with page.expect_download() as d:
        view.locator("#save").click()
    note = folder / "preset.md"
    d.value.save_as(note)
    view.locator("#word").fill("ABC")
    view.locator("#file").set_input_files(note)
    frame.wait_for_function("el('word').value==='時空 O'")
    view.locator("#reverse").check()
    with page.expect_download(timeout=90000) as d:
        view.locator("#sequence").click()
    path = folder / "frames.zip"
    d.value.save_as(path)
    with ZipFile(path) as archive:
        assert len(archive.namelist()) == 120 and archive.testzip() is None
        for i in range(120):
            data = archive.read(f"type-{i:04}.png")
            assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[25] == 6
        assert len(archive.read("type-0119.png")) > len(archive.read("type-0000.png"))
    page.set_viewport_size({"width": 375, "height": 812})
    view.locator("#shuffle").click()
    assert frame.evaluate("document.documentElement.scrollWidth<=innerWidth")
    page.click("#physicsTab")
    assert page.is_visible("#run")
    assert not errors, errors


if __name__ == "__main__":
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as folder:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        check(browser.new_page(), Path(folder))
        browser.close()
        print("PASS Type FX")
