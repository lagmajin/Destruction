"""Optional Playwright check for a running local lab and a generated bundle."""

import argparse
import json
import shutil
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright


def check(page, url, bundle, folder):
    errors = []
    page.on("pageerror", lambda error: errors.append(error))
    if bundle:
        page.set_content(bundle.read_text(encoding="utf-8"))
    else:
        page.goto(url)
    page.wait_for_function("data && data.events.length>0")
    assert page.evaluate("data.amplitudes.length===data.polys.length && Math.max(...data.amplitudes)>0")
    # Per-hit snapshots are exported and differ from the max-arrival history.
    assert page.evaluate(
        "data.fields.length>=data.hits.length"
        " && data.fields.length<=data.hits.length+data.returns.length"
    )
    assert page.evaluate("data.fields.every(f=>f.amps.length===data.polys.length)")
    assert page.evaluate(
        """()=>{
          $('stressMode').value=String(data.fields.length-1);
          $('stressMode').dispatchEvent(new Event('change'));
          const ok=$('stressMode').value===String(data.fields.length-1);
          $('stressMode').value='history';
          $('stressMode').dispatchEvent(new Event('change'));
          return ok;
        }"""
    )
    assert page.evaluate("""()=>{
      seek(data.contact+55);draw();
      const on=ctx.canvas.toDataURL();
      $('stress').click();
      const off=ctx.canvas.toDataURL();
      $('stress').click();
      return on!==off && ctx.canvas.toDataURL()===on;
    }""")
    assert page.evaluate("""()=>{
      seek(0);
      const canvas=ctx.canvas;
      if(particles.some(p=>p.start<data.contact))return false;
      if(!particles.some(p=>p.ground))return false;
      seek(data.contact+55);
      const before=canvas.toDataURL();
      seek(1200);seek(data.contact+55);
      if(before!==canvas.toDataURL())return false;
      $('dust').value=0;draw();
      const changed=canvas.toDataURL()!==before;
      $('dust').value=100;seek(0);
      return changed;
    }""")
    page.click("#hit")
    page.click("#next")
    assert page.evaluate("tick>data.contact")
    page.click('[data-m="wood"]')
    page.locator("#mass").press("ArrowRight")
    page.click("#run")
    page.wait_for_function("data.params.material==='wood'")
    with page.expect_download() as download:
        page.click("#save")
    target = folder / "run.json"
    download.value.save_as(target)
    assert json.loads(target.read_text(encoding="utf-8"))["params"]["material"] == "wood"
    page.click('[data-m="glass"]')
    page.locator("#drops").press("End")
    if not bundle:
        page.locator("#mass").fill("12")
    page.click("#run")
    page.wait_for_function("data.hits.length===2 && data.returns.length===2")
    # With several waves, a snapshot differs from the max-arrival history.
    assert page.evaluate(
        "data.fields.length>=2"
        " && data.fields.some(f=>f.amps.some((v,i)=>v!==data.amplitudes[i]))"
    )
    page.evaluate("seek(0)")
    for _ in range(4):
        page.click("#hit")
    assert page.evaluate("tick===data.returns[1].tick")
    page.locator("#drops").press("Home")
    if bundle:
        page.select_option("#presetSeed", "8")
        page.locator("#mass").fill("2")
    else:
        page.locator("#seed").fill("8")
        page.locator("#mass").fill("14")
    page.click("#run")
    page.wait_for_function("data.params.seed===8 && data.params.mass===14")
    assert page.evaluate("data.returns[0].first===1 && data.events.length===1")
    page.evaluate("seek(0)")
    page.click("#hit")
    page.click("#hit")
    assert page.evaluate("tick===data.returns[0].tick")
    if not bundle:
        page.locator("#seed").fill("7")
    page.click("#zoom")
    assert page.get_attribute("#zoom", "aria-pressed") == "true"
    page.click("#zoom")
    page.select_option("#stack", "45")
    if not bundle:
        page.locator("#mass").fill("36")
    page.click("#run")
    page.wait_for_function("data.params.stack===45")
    assert page.evaluate("data.markers.length") == 3
    assert page.evaluate(
        "data.amplitudes.length===data.polys.length"
        " && data.amplitudes.slice(data.levels[1].start).some(v=>v>0)"
    )
    assert page.evaluate(
        "data.fields.some(f=>f.kind==='storey' && f.level>0"
        " && f.amps.slice(data.levels[1].start).some(v=>v>0))"
    )
    page.locator("#dust").fill("140")
    with page.expect_download() as download:
        page.click("#noteSave")
    note = folder / "stack.md"
    download.value.save_as(note)
    page.set_input_files("#file", target)
    page.wait_for_function("data.params.stack===0")
    assert page.input_value("#dust") == "100"
    page.set_input_files("#file", note)
    page.wait_for_function("data.params.stack===45")
    assert page.input_value("#dust") == "140"
    page.select_option("#stack", "-1")
    page.click("#run")
    page.wait_for_function("data.params.gap===36")
    assert page.evaluate(
        "data.tiles.length===data.frames.length && data.tiles[0].length===10"
    )
    page.click("#hit")
    page.click("#next")
    page.select_option("#stack", "-3")
    if not bundle:
        page.locator("#mass").fill("24")
    page.click("#run")
    page.wait_for_function('data.params.material==="plastic"')
    assert page.evaluate("particles.length===0")
    page.evaluate("seek(duration)")
    assert page.evaluate("Number(displacement(index))>90")
    with page.expect_download() as download:
        page.click("#noteSave")
    download.value.save_as(note)
    page.select_option("#stack", "-2")
    page.click("#run")
    page.wait_for_function('data.params.material==="elastic"')
    page.set_input_files("#file", note)
    page.wait_for_function('data.params.material==="plastic"')
    page.set_viewport_size({"width": 375, "height": 812})
    assert page.evaluate("document.documentElement.scrollWidth") <= 375
    if page.is_visible("#record"):
        page.select_option("#rate", "2")
        with page.expect_download() as download:
            page.click("#record")
            assert page.is_disabled("#run")
        movie = folder / download.value.suggested_filename
        download.value.save_as(movie)
        assert movie.stat().st_size > 10000
    for mode, kind, count in [("-12", "Pair", 2), ("-14", "Floor", 1)]:
        page.select_option("#stack", mode)
        page.check("#secondary")
        page.click("#run")
        page.wait_for_function("!$('run').disabled && data.params.trial > 0")
        assert page.evaluate("data.splits.length") == count
        page.click("#to" + kind)
        assert page.is_visible("#details")
        assert page.evaluate("tick===data.splits[0].tick")
        if count == 2:
            page.click("#toPair")
            assert page.evaluate("selection.parent===data.splits[1].parent")
        position = page.evaluate("tick")
        for flag in (0, 1):
            page.click("#compare")
            page.wait_for_function(
                f"!$('run').disabled && data.params.secondary==={flag}"
            )
            assert page.evaluate("!playing && tick") == position
            assert page.is_checked("#secondary") == bool(flag)
        page.uncheck("#secondary")
        page.click("#run")
        page.wait_for_function("!$('run').disabled && !data.params.secondary")
        assert page.evaluate("!data.splits.length && !data.children.length")
        assert page.is_disabled("#to" + kind)
        assert page.evaluate("document.documentElement.scrollWidth") <= 375
    for filename, enabled in [("cascade", 0), ("secondary", 1)]:
        page.set_input_files("#file", Path("examples") / (filename + ".md"))
        page.wait_for_function(
            f"data.params.mass===36 && data.params.secondary==={enabled} && !$('run').disabled"
        )
    assert page.evaluate("data.splits.length") == 53
    # Secondary splits raise dust at their contact point, tinted by material.
    assert page.evaluate("""()=>{
      const hit=data.splits[0];
      return emitDust(data).some(p=>Math.abs(p.start-hit.tick)<=5
        && Math.hypot(p.x-hit.point[0],p.y-hit.point[1])<30);
    }""")
    page.click("#toFloor")
    page.click("#zoom")
    assert page.is_visible("#details")
    if not bundle:
        page.select_option("#stack", "0")
        page.click('[data-m="wood"]')
        assert page.is_visible("#grain_angle")
        page.locator("#grain_angle").fill("45")
        page.locator("#mass").fill("36")
        page.click("#run")
        page.wait_for_function("data.params.grain_angle===45 && !$('run').disabled")
        assert page.locator("#grainOut").inner_text() == "45°"
        assert page.evaluate("data.friction.length>0 && particles.some(p=>p.smoke)")
        page.locator("#wind").fill("50")
        assert page.locator("#windLevel").inner_text() == "50 px/s"
        assert page.evaluate("""()=>{
          const p={x:1,y:2,vx:10,vy:-30,phase:0};
          return smokePosition(p,0,50)[0]===1 && smokePosition(p,0,50)[1]===2
            && smokePosition(p,1,50)[0]>smokePosition(p,1,0)[0];
        }""")
    assert not errors, errors
    page.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=3000)
    args = parser.parse_args()
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch(executable_path=shutil.which("chromium"))
        for bundle in (None, Path("replay.html")):
            page = browser.new_page(viewport={"width": 1300, "height": 860})
            check(page, f"http://127.0.0.1:{args.port}", bundle, Path(tmp))
            print("PASS", bundle or "server")
        page = browser.new_page()
        page.route("http://offline.test/", lambda route: route.fulfill(
            body=Path("replay.html").read_bytes(), content_type="text/html; charset=utf-8"))
        page.goto("http://offline.test/")
        assert page.evaluate("offline && document.querySelector('#sphere3dLink').hidden")
        assert page.evaluate("Array.from(document.querySelectorAll('a[id$=Link]')).every(a=>a.hidden)")
        page.close()
        browser.close()
