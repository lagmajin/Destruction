import math
import unittest

import pymunk as pm

from fracture import MATERIALS
from impact import EJECT_MAX, HZ, Impact


def run(sim, ticks=400):
    for _ in range(ticks):
        sim.step()
    return sim


class FractureTests(unittest.TestCase):
    def test_panels(self):
        for material in MATERIALS:
            for x in (320, 640, 940):
                sim = Impact(x=x, material=material)
                self.assertEqual(sim.ball.position.x, x)
                self.assertAlmostEqual(sum(p.area for p in sim.parts), 832 * 68)
                self.assertEqual(sim.panel.unsupported(set()), set())
                self.assertEqual(len(sim.panel.distances((x, 306))), len(sim.parts))

    def test_mass_response(self):
        small, medium, large = [run(Impact(mass=m)) for m in (12, 18, 36)]
        self.assertFalse(small.broken)
        self.assertTrue(small.detached < medium.detached < large.detached)
        self.assertEqual(len(large.detached), len(large.parts))
        self.assertGreater(len({t for t, _, _ in large.events}), 10)
        self.assertEqual(len(large.events), len(large.parts))

    def test_impact_origin(self):
        for x in (380, 890):
            sim = run(Impact(x=x), 220)
            self.assertFalse(sim.events)
            run(sim, 120)
            tick, index, _ = sim.events[0]
            self.assertEqual(tick, sim.contact)
            self.assertLess(abs(sim.panel.centers[index].x - x), 60)

    def test_wave_front(self):
        sim = Impact()
        panel = sim.panel
        point = (640, 306)
        field = panel.wave(point, 2.0)
        root = min(
            range(len(panel.polys)),
            key=lambda i: panel.centers[i].get_distance(point),
        )
        self.assertEqual(field[root][0], 0.0)
        self.assertAlmostEqual(field[root][1], 2.0)
        for cost, amp in field.values():
            self.assertTrue(math.isfinite(amp) and 0 < amp <= 2.0)
            self.assertGreaterEqual(cost, 0.0)
        self.assertEqual(field, panel.wave(point, 2.0))
        # A weaker wave reaches a subset of cells with lower amplitude.
        weaker = panel.wave(point, 1.2)
        self.assertLessEqual(set(weaker), set(field))
        for i, (cost, amp) in weaker.items():
            self.assertGreaterEqual(cost, field[i][0])
            self.assertLessEqual(amp, field[i][1])
        blocked = panel.neighbors[root][0]
        self.assertNotIn(blocked, panel.wave(point, 2.0, exclude={blocked}))

    def test_front_advances(self):
        from fracture import Front

        panel = Impact().panel
        root = min(
            range(len(panel.polys)),
            key=lambda i: panel.centers[i].get_distance((640, 306)),
        )
        front = Front(panel, root, 2.0)
        self.assertEqual(front.advance(0), [])  # nothing moves in zero ticks
        fresh = front.advance(10**6)
        self.assertGreater(len(fresh), 5)
        self.assertEqual(len(fresh), len(set(fresh)))
        for tick, amp in front.reached.values():
            self.assertTrue(0 < amp <= 2.0)
            self.assertGreaterEqual(tick, 0)
        blocked = panel.neighbors[root][0]
        stopped = Front(panel, root, 2.0)
        stopped.advance(10**6, blocked={blocked})
        self.assertNotIn(blocked, stopped.reached)

    def test_wave_ejection(self):
        sim = Impact()
        shape = sim.parts[0]
        body = shape.body
        body.body_type = pm.Body.DYNAMIC
        shape.density = sim.spec.density
        sim.wave_origin = body.position + pm.Vec2d(-30, 0)
        sim.arrival[0] = 1.0
        sim._eject(0, shape)
        self.assertGreater(body.velocity.x, 0)
        self.assertAlmostEqual(body.velocity.y, 0, places=6)
        self.assertAlmostEqual(body.velocity.length, 55.0, places=6)
        # The kick is capped for strong arrivals.
        capped = Impact()
        shape = capped.parts[0]
        shape.body.body_type = pm.Body.DYNAMIC
        shape.density = capped.spec.density
        capped.wave_origin = shape.body.position + pm.Vec2d(0, -30)
        capped.arrival[0] = 100.0
        capped._eject(0, shape)
        self.assertAlmostEqual(shape.body.velocity.y, EJECT_MAX, places=6)

    def test_damage_accumulates(self):
        sim = Impact()
        sim.rupture[5] = .6
        sim._deposit({5: (100.0, .45)}, 0)
        self.assertIn(5, [i for cells in sim.schedule.values() for i in cells])
        fresh = Impact()
        fresh._deposit({5: (100.0, .45)}, 0)
        self.assertFalse(fresh.schedule)
        self.assertAlmostEqual(fresh.rupture[5], 0.0)

    def test_support_loss(self):
        sim = Impact()
        self.assertEqual(
            sim.panel.unsupported(sim.panel.supports),
            set(range(len(sim.parts))) - sim.panel.supports,
        )

    def test_reproducible(self):
        self.assertEqual(run(Impact(seed=10)).events, run(Impact(seed=10)).events)

    def test_studio_material_mapping(self):
        from palette import MATERIALS, srgb_linear, studio_materials

        studio = studio_materials()
        self.assertEqual(
            set(studio), {"Glaze", "Core", "Fresh surface", "Inner glaze"}
        )
        self.assertEqual(studio["Glaze"], srgb_linear(MATERIALS["glass"][1]))
        self.assertEqual(studio["Core"], srgb_linear(MATERIALS["glass"][2]))
        for value in studio.values():
            self.assertEqual(len(value), 3)
            self.assertTrue(all(0 <= v <= 1 for v in value))
        # The fresh surface is lighter than the core; the inner glaze darker.
        self.assertGreater(sum(studio["Fresh surface"]), sum(studio["Core"]))
        self.assertLess(sum(studio["Inner glaze"]), sum(studio["Glaze"]))

    def test_ball_gradient(self):
        import json
        from pathlib import Path

        from lab import page
        from palette import BALL, BALL_RINGS, ball_color, ball_rim_rgb
        from render import sphere

        self.assertEqual(ball_color(0), (255, 230, 172))
        self.assertEqual(ball_color(0.56), (255, 128, 67))
        self.assertEqual(ball_color(1), (198, 53, 35))
        self.assertEqual(ball_rim_rgb(), (255, 233, 194))
        self.assertEqual(BALL["ghost"], (255, 128, 67))
        self.assertEqual(BALL_RINGS, 49)
        self.assertEqual(sphere().size, (98, 98))
        # The ball crack colours are shared, not repeated as literals.
        for value in ("#471d1b", "#752c20", "#ffb35c", "#54231e"):
            self.assertNotIn(value, Path("lab.html").read_text(encoding="utf-8"))
            self.assertNotIn(value, Path("ball_damage.py").read_text(encoding="utf-8"))
        self.assertEqual(
            {k for k in BALL if k.startswith("crack_")},
            {"crack_halo", "crack_dark", "crack_branch", "crack_bright"},
        )
        # render.py samples the ramp; the browser receives the same stops.
        self.assertIn("ball_color(", Path("render.py").read_text(encoding="utf-8"))
        self.assertIn(json.dumps(BALL, separators=(",", ":")), page([]))
        # Rim and ghost are not repeated as literals in the renderers.
        for name in ("render.py", "chain_movie.py", "bend_movie.py", "closeup.py"):
            self.assertNotIn("(255, 128, 67)", Path(name).read_text(encoding="utf-8"))
        self.assertNotIn("#ffe9c2", Path("lab.html").read_text(encoding="utf-8"))

    def test_lettering_palette(self):
        import html
        import json
        from pathlib import Path

        from lab import page
        from palette import LETTERING

        document = page([])
        self.assertIn(
            html.escape(json.dumps(LETTERING, separators=(",", ":"))), document
        )
        source = Path("lettering.html").read_text(encoding="utf-8")
        self.assertIn("inkStyle.glow", source)
        self.assertIn("inkStyle.spark", source)

    def test_bend_movie_beam_colours(self):
        from bend_movie import CYAN, LIME
        from palette import MATERIALS

        self.assertEqual(CYAN, MATERIALS["elastic"][2])
        self.assertEqual(LIME, MATERIALS["plastic"][2])

    def test_studio_props(self):
        from pathlib import Path

        from palette import STUDIO_PROPS

        self.assertEqual(
            set(STUDIO_PROPS), {"world", "floor", "steel", "stripe", "orange"}
        )
        for value in STUDIO_PROPS.values():
            self.assertEqual(len(value), 3)
            self.assertTrue(all(0 <= v <= 1 for v in value))
        # studio.py reads every prop from the palette (bpy is not importable).
        source = Path("studio.py").read_text(encoding="utf-8")
        for name in STUDIO_PROPS:
            self.assertIn(f'STUDIO_PROPS["{name}"]', source)

    def test_shared_material_palette(self):
        import json

        from PIL import ImageColor

        from lab import page
        from palette import DUST, MATERIALS, SPARK_ACCENTS, SPARK_BASES
        from render import MATERIAL_EDGE, MATERIAL_SPARK, PALETTE
        from render import SPARK_ACCENTS as RENDER_ACCENTS

        for name, (_, fill, edge) in MATERIALS.items():
            self.assertEqual(PALETTE[name][0], ImageColor.getrgb(fill))
            self.assertEqual(PALETTE[name][1], edge)
            self.assertEqual(MATERIAL_EDGE[name], edge)
        self.assertIs(MATERIAL_SPARK, SPARK_BASES)
        self.assertEqual(RENDER_ACCENTS, SPARK_ACCENTS)
        # The served page carries the same tables for the browser.
        html = page([])
        for name, (label, fill, edge) in MATERIALS.items():
            self.assertIn(f'"{name}":["{label}","{fill}","{edge}"]', html)
        from pathlib import Path

        from palette import DOMINO, RIMS
        from render import DOMINO as RENDER_DOMINO

        self.assertIs(RENDER_DOMINO, DOMINO)
        from palette import BACKGROUND, EFFECTS, FLASH

        for table in (DUST, DOMINO, EFFECTS, FLASH, RIMS, SPARK_BASES, SPARK_ACCENTS):
            self.assertIn(json.dumps(table, separators=(",", ":")), html)
        for name in ("render.py", "lab.html"):
            source = Path(name).read_text(encoding="utf-8")
            for value in EFFECTS.values():
                self.assertNotIn(value, source)
        from palette import SPLIT_LABELS

        for name in ("render.py", "lab.html", "compare_movie.py"):
            source = Path(name).read_text(encoding="utf-8")
            for value in SPLIT_LABELS.values():
                self.assertNotIn(value, source)
        self.assertIn(BACKGROUND, html)
        for name in ("render.py", "bend_movie.py", "lab.html"):
            source = Path(name).read_text(encoding="utf-8")
            for value in FLASH.values():
                self.assertNotIn(value, source)
        for name in ("compare_movie.py", "rebound_movie.py"):
            source = Path(name).read_text(encoding="utf-8")
            self.assertIn("SCENE_INK", source)
            self.assertNotIn("#09111c", source)
        for name in (
            "render.py",
            "chain_movie.py",
            "bend_movie.py",
            "closeup.py",
            "secondary_movie.py",
        ):
            source = Path(name).read_text(encoding="utf-8")
            for value in ("#0a1220", "#0a121e", "#09121e"):
                self.assertNotIn(value, source)
        # Rim colours are no longer repeated in the renderers.
        for name in ("render.py", "chain_movie.py", "secondary_movie.py", "closeup.py"):
            source = Path(name).read_text(encoding="utf-8")
            for value in RIMS.values():
                self.assertNotIn(f'"{value}"', source)

    def test_material_response(self):
        counts = [len(run(Impact(material=m)).detached) for m in MATERIALS]
        self.assertEqual(len(set(counts)), 3)

    def test_settling(self):
        sim = run(Impact(), 3 * HZ)
        self.assertGreater(sum(p.body.position.y > 550 for p in sim.secondary.live), 50)
        self.assertTrue(550 < sim.ball.position.y < 600)

    def test_limits(self):
        for kwargs in [{"x": 230}, {"mass": 0}, {"threshold": 0}, {"velocity": -1}]:
            with self.assertRaises(ValueError):
                Impact(**kwargs)

    def test_arrested_cracks(self):
        weak = run(Impact(mass=9))
        cracked = run(Impact(mass=12))
        self.assertFalse(weak.cracks)
        self.assertGreater(len(cracked.cracks), 5)
        self.assertFalse(cracked.detached)
        self.assertEqual(len({c[2:4] for c in cracked.cracks}), len(cracked.cracks))
        # The display is a network: some edges are side branches off the
        # least-cost tree, not part of it.
        parents = {}
        cracked.panel.wave(cracked.first_point, cracked.hits[0]["ratio"], parents=parents)
        tree = {tuple(sorted((i, j))) for j, i in parents.items()}
        edges = {tuple(sorted(c[4:6])) for c in cracked.cracks}
        self.assertTrue(edges - tree)
        cells = {cracked.cracks[0][4], cracked.cracks[0][5]}
        for start, end, a, b, i, j in cracked.cracks:
            # Edges follow the wave tree, so each one touches the front so far.
            self.assertTrue(i in cells or j in cells)
            cells.update((i, j))
            self.assertIn(j, cracked.panel.neighbors[i])
            self.assertGreater(end, start)
            self.assertGreaterEqual(start, cracked.contact)

    def test_rebound_damage(self):
        intact, chipped = [run(Impact(seed=1, mass=m), 3 * HZ) for m in (12, 14)]
        for sim in (intact, chipped):
            self.assertEqual(len(sim.hits), 1)
            self.assertTrue(sim.returns)
            contact = sim.returns[0]
            self.assertGreater(contact["tick"], sim.contact + 100)
            self.assertLess(contact["energy"], sim.hits[0]["energy"])
            self.assertGreater(contact["speed"], 0)
        self.assertEqual(len(intact.returns), 1)
        self.assertFalse(intact.returns[0]["failed"])
        self.assertFalse(intact.events)
        # The rebound wave may complete the break and let the ball bounce
        # back for further contacts, so only the first return is pinned.
        self.assertEqual(chipped.returns[0]["first"], 1)
        self.assertTrue(chipped.returns[0]["failed"])
        self.assertEqual(chipped.events[1][0], chipped.returns[0]["tick"])
        self.assertGreater(len(chipped.events), 1)
        self.assertEqual(len(chipped.detached), len(chipped.events))
        self.assertEqual(len({e[1] for e in chipped.events}), len(chipped.events))

    def test_no_ghost_contacts(self):
        through = run(Impact(mass=36), 3 * HZ)
        self.assertEqual(through.returns, [])
        resting = Impact(mass=9)
        resting.ball.position = (640, 258)
        run(resting, 2 * HZ)
        self.assertFalse(resting.returns)
        self.assertFalse(resting.events)

    def test_repeated_load(self):
        sim = run(Impact(mass=12, drops=8), 3 * HZ)
        self.assertEqual(len(sim.hits), 2)
        self.assertEqual(sim.duration, 4 * HZ)
        # Each drop deposits damage, so ratios rise until the stored
        # amplitude plus the rebound wave completes cells after the second hit.
        self.assertLess(sim.hits[0]["ratio"], sim.hits[1]["ratio"])
        self.assertLess(sim.hits[1]["ratio"], 1)
        self.assertEqual([h["failed"] for h in sim.returns], [False, True])
        self.assertEqual(sim.events[0][0], sim.returns[-1]["tick"])
        self.assertEqual(len({c[2:4] for c in sim.cracks}), len(sim.cracks))
        # After the first separation no further drops are reset; the ball
        # may still re-hit the panel on its own.
        self.assertTrue(sim.broken)

    def test_json(self):
        from lab import settings, simulate

        playback = simulate(settings("mass=12&drops=8"))
        self.assertEqual(playback["frames"][-1][0], 4 * HZ)
        self.assertEqual(playback["markers"], [255, 419, 735, 899])
        self.assertEqual(len(playback["amplitudes"]), len(playback["polys"]))
        self.assertTrue(all(a >= 0 for a in playback["amplitudes"]))
        self.assertGreater(max(playback["amplitudes"]), 0)
        # Every hit solves a field; a rebound only does when it breaks through.
        self.assertGreaterEqual(len(playback["fields"]), len(playback["hits"]))
        self.assertLessEqual(
            len(playback["fields"]),
            len(playback["hits"]) + len(playback["returns"]),
        )
        for field in playback["fields"]:
            self.assertIn(field["kind"], ("hit", "return"))
            self.assertEqual(len(field["amps"]), len(playback["polys"]))
            self.assertGreater(max(field["amps"]), 0)
        for row in playback["frames"]:
            self.assertEqual(
                len(row), 3 + 3 * sum(tick < row[0] for tick, *_ in playback["events"])
            )
        with self.assertRaises(ValueError):
            settings("material=unknown")
        with self.assertRaises(ValueError):
            simulate(settings("drops=9"))

    def test_stack_replay(self):
        from lab import settings, simulate

        query = "stack=45&mass=36&secondary=0"
        replay = simulate(settings(query))
        self.assertEqual(replay["version"], 2)
        self.assertEqual(replay["hz"], 480)
        self.assertEqual(
            [l["material"] for l in replay["levels"]], ["glass", "wood", "concrete"]
        )
        starts = [l["start"] for l in replay["levels"]]
        self.assertEqual(starts, [0, 108, 179])
        self.assertEqual(len(replay["amplitudes"]), len(replay["polys"]))
        self.assertTrue(any(replay["amplitudes"][starts[1] : starts[2]]))
        self.assertTrue(any(replay["amplitudes"][starts[2] :]))
        # Lower storeys record their own failure fields, not only the maximum.
        self.assertTrue(
            any(f["kind"] == "storey" and f["level"] > 0 for f in replay["fields"])
        )
        self.assertTrue(
            all(len(f["amps"]) == len(replay["polys"]) for f in replay["fields"])
        )
        events = replay["events"]
        # Contact impulses go through a rigid-body solver whose last-bit
        # rounding differs between platforms, so the exact release count and
        # the third marker are not pinned to one machine's result. Recorded
        # examples show 233 events with the third marker at 824, and some
        # builds produce 240 at 860. Every storey must still fail, in order,
        # and the replay must stay self-consistent.
        self.assertTrue(200 <= len(events) <= 300, len(events))
        self.assertEqual(len({e[1] for e in events}), len(events))
        ticks = [t for t, *_ in events]
        self.assertEqual(ticks, sorted(ticks))
        ends = starts[1:] + [len(replay["polys"])]
        counts = [sum(s <= i < e for _, i, _ in events) for s, e in zip(starts, ends)]
        self.assertGreaterEqual(counts[0], 100)  # the struck panel nearly clears
        self.assertTrue(30 <= counts[1] <= 71, counts[1])
        self.assertTrue(60 <= counts[2] <= 116, counts[2])
        firsts = {
            min(t for t, i, _ in events if s <= i < e)
            for s, e in zip(starts[1:], ends[1:])
        }
        self.assertEqual(
            replay["markers"],
            sorted({h["tick"] for h in replay["hits"] + replay["returns"]} | firsts),
        )
        # Each frame carries one triple per already released fragment.
        for row in replay["frames"]:
            self.assertEqual(len(row), 3 + 3 * sum(t < row[0] for t in ticks))
        again = simulate(settings(query))
        self.assertEqual(again["events"], events)

    def test_invalid_settings(self):
        from lab import settings

        for q in ["seed=-2", "stack=12", "stack=45&drops=2", "x=foo", "missing=0"]:
            with self.assertRaises(ValueError):
                settings(q)

    def test_domino_trigger(self):
        from domino import Domino

        sim = Domino()
        run(sim, HZ)
        self.assertGreater(sim.toppled(), 0)
        self.assertLess(sim.toppled(), 10)
        self.assertAlmostEqual(sim.ball.position.x, 532)
        self.assertFalse(sim.events)
        run(sim, 2 * HZ)
        self.assertEqual(sim.toppled(), 10)
        self.assertGreater(sim.hit_x, 600)
        self.assertGreater(sim.contact, 2 * HZ)
        self.assertTrue(sim.broken)


class BeamTests(unittest.TestCase):
    def test_hinge_rupture(self):
        from bending import Beam

        heavy = Beam(mass=36, yield_angle=0.045)
        light = Beam(mass=8, yield_angle=0.045)
        for _ in range(4 * HZ):
            heavy.step()
            light.step()
        self.assertGreaterEqual(sum(j is None for j in heavy.joints), 1)
        self.assertGreater(max(heavy.plastic), heavy.rupture_angle)
        self.assertFalse(any(j is None for j in light.joints))

    def test_residual_deflection(self):
        from lab import settings, simulate

        for material in ("elastic", "plastic"):
            data = simulate(settings("material=" + material))
            self.assertLess(data["contact"], data["unload"])
            self.assertEqual(len(data["frames"]), len(data["profiles"]))
            self.assertEqual(len(data["hinges"]), len(data["profiles"]))
            if material == "elastic":
                self.assertFalse(any(data["hinges"]))
            else:
                self.assertTrue(any(data["hinges"]))
            displacements = [
                p[13][1] - data["profiles"][0][13][1] for p in data["profiles"]
            ]
            self.assertGreater(max(displacements), 100)
            if material == "elastic":
                self.assertLess(abs(displacements[-1]), 2)
            else:
                self.assertGreater(displacements[-1], 90)

    def test_invalid_beam(self):
        from lab import settings

        for options in ("mass=99", "x=300", "stack=45", "drops=2", "gap=36"):
            with self.assertRaises(ValueError):
                settings("material=plastic&" + options)


class BallSurfaceTests(unittest.TestCase):
    def test_rebound_extends_crack(self):
        sim = run(Impact(mass=12), 255)
        self.assertFalse(sim.surface.cracks)
        run(sim, 300)
        first, second = sim.surface.cracks
        self.assertGreater(second["tick"], first["tick"])
        self.assertEqual(second["lines"][0][0], first["lines"][0][-1])
        for hit in sim.surface.cracks:
            for line in hit["lines"]:
                self.assertTrue(all(x * x + y * y < 48**2 for x, y in line))

    def test_crack_branches(self):
        sim = run(Impact(mass=36), 600)
        self.assertTrue(sim.surface.cracks)
        self.assertTrue(any(len(hit["lines"]) >= 4 for hit in sim.surface.cracks))
        for hit in sim.surface.cracks:
            for line in hit["lines"]:
                self.assertTrue(all(x * x + y * y < 48**2 for x, y in line))

    def test_ball_track(self):
        from lab import settings, simulate

        for query in ("mass=14&secondary=0", "material=elastic"):
            replay = simulate(settings(query))
            self.assertEqual(len(replay["frames"]), len(replay["ballAngles"]))
            self.assertGreaterEqual(replay["ballCracks"][0]["tick"], replay["contact"])
