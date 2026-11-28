"""Headless FreeCAD test for corner notches and lateral grooves.

Run (FreeCADCmd exits 0 even on exceptions, so check the marker line):
  flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_notch_test.py
Output: tests/out/fc_notch_test.txt; success ends with KNUT_NOTCH_OK.

Checks: every log a single valid solid; zero interference volume between all
log pairs (crossing logs at corners and stacked logs within a wall) for a
rectangle and for a 60/120 degree parallelogram; NotchType None brings the
overlap back; recompute after parameter edits; save and reopen; timings.
"""
import math
import os
import sys
import time
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)
out = open(os.path.join(OUT, "fc_notch_test.txt"), "w")

#: Pairwise common volume below this counts as touching (mm^3). A log is
#: about 3e8 mm^3; this is far below a single cubic centimetre.
TOL_VOLUME = 1.0


def log(*a):
    out.write(" ".join(str(x) for x in a) + "\n")
    out.flush()


def check(cond, msg):
    log(("PASS " if cond else "FAIL ") + msg)
    if not cond:
        raise AssertionError(msg)


try:
    import FreeCAD as App
    import freecad

    if os.path.join(ROOT, "freecad") not in list(freecad.__path__):
        freecad.__path__.append(os.path.join(ROOT, "freecad"))
    from freecad.knut import features, geometry
    from freecad.knut.layout import rectangle

    def all_logs(walls):
        return [(w.WallIndex, i, s) for w in walls for i, s in enumerate(w.Shape.Solids)]

    def interference(walls):
        """Total and worst common volume over all overlapping log pairs."""
        logs = all_logs(walls)
        total, worst, pairs, tested = 0.0, (0.0, None), 0, 0
        for i in range(len(logs)):
            for j in range(i + 1, len(logs)):
                a, b = logs[i][2], logs[j][2]
                if not a.BoundBox.intersect(b.BoundBox):
                    continue
                tested += 1
                v = a.common(b).Volume
                if v > 1e-9:
                    pairs += 1
                total += v
                if v > worst[0]:
                    worst = (v, (logs[i][:2], logs[j][:2]))
        return total, worst, pairs, tested

    def validity(walls):
        ok = True
        for w in walls:
            ok &= w.Shape.isValid()
            for s in w.Shape.Solids:
                ok &= s.isValid() and s.Volume > 0 and len(s.Shells) == 1
        return ok

    D, H, N = 250.0, 220.0, 12
    doc = App.newDocument("KnutNotch")

    # --- Rectangle, notches off: the step 1 overlap is there -----------------
    t0 = time.time()
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, Diameter=D,
                                CourseHeight=H, LogCount=N, ProjectionMode="Factor of D",
                                NotchType="None (logs overlap)", LongGroove=False)
    log(f"time build no notches {time.time() - t0:.2f}s")
    walls = features.walls_of(ws)
    total, worst, pairs, tested = interference(walls)
    log(f"no notches: interference {total:.0f} mm3 over {pairs} pairs ({tested} tested)")
    check(pairs > 0 and total > 1e6, "without notches logs overlap")
    vol_raw = sum(s.Volume for _, _, s in all_logs(walls))

    # --- Saddle notch + long groove -------------------------------------------
    ws.NotchType = "Saddle (round notch)"
    ws.LongGroove = True
    t0 = time.time()
    doc.recompute()
    t_notch = time.time() - t0
    log(f"time recompute with notches, {4 * N} logs: {t_notch:.2f}s")
    check(validity(walls), "all notched logs valid single solids")
    check(sum(len(w.Shape.Solids) for w in walls) == 4 * N, "log count unchanged")
    t0 = time.time()
    total, worst, pairs, tested = interference(walls)
    log(f"time interference check {time.time() - t0:.2f}s")
    log(f"saddle: interference total {total:.4f} mm3, worst {worst}, "
        f"{pairs} nonzero of {tested} tested pairs")
    check(total < TOL_VOLUME, f"zero interference between all log pairs ({total:.4f} mm3)")
    vol = sum(s.Volume for _, _, s in all_logs(walls))
    log(f"volume removed by notches and grooves {(vol_raw - vol) / 1e9:.4f} m3 "
        f"of {vol_raw / 1e9:.3f} m3")
    check(vol < vol_raw, "notching removed wood")
    check(any("3/8 D" in w for w in ws.Warnings), "groove width warning shown for H=220")
    check(any("ILBA's minimum" in w for w in ws.Warnings), "projection warning for 1.4 D")
    log("warnings:", list(ws.Warnings))

    # Contact: every overlapping pair that was cut now touches (no gap), so
    # courses sit exactly at course height and cups bear on the log below.
    gaps = []
    by = {(w.WallIndex, i): s for w in walls for i, s in enumerate(w.Shape.Solids)}
    plan = features.notch_plan_for(ws)
    for c in plan.all_cuts:
        gaps.append(by[c.upper].distToShape(by[c.lower])[0])
    log(f"contact: {len(gaps)} cut pairs, max gap {max(gaps):.2e} mm")
    check(max(gaps) < 1e-6, "every notched/grooved pair is in contact")

    # Cache effect: rebuild everything without and with the shape cache
    lay = features.layout_for(ws)
    bk = {(lg.wall, lg.course): lg for lg in lay.logs}
    t0 = time.time()
    for w in lay.walls:
        geometry.wall_shape(w, plan, bk, use_cache=False)
    t_nocache = time.time() - t0
    geometry.clear_cache()
    t0 = time.time()
    for w in lay.walls:
        geometry.wall_shape(w, plan, bk)
    t_cold = time.time() - t0
    log(f"time 48 logs: no cache {t_nocache:.2f}s, cold cache {t_cold:.2f}s, "
        f"stats {geometry.cache_stats}")

    # Notch geometry spot checks on wall 0, log 0 (whole log over two half logs)
    w0 = walls[0].Shape.Solids[0]
    # The cup reaches up to the top of the half log below: z = (D/2 - H/2) + D/2
    cup_top = D - H / 2
    p_in_cup = App.Vector(6000, 0, cup_top - 5)
    check(not w0.isInside(p_in_cup, 1e-6, True), "cup is hollow at the corner")
    check(w0.isInside(App.Vector(6000, 0, cup_top + 5), 1e-6, True),
          "wood above the cup")
    check(w0.isInside(App.Vector(3000, 0, 5), 1e-6, True),
          "bottom log has no groove (sits on sill)")
    w0b = walls[0].Shape.Solids[1]  # course 1, grooved over course 0
    z1 = D / 2 + H
    check(not w0b.isInside(App.Vector(3000, 0, z1 - D / 2 + 5), 1e-6, True),
          "course 1 grooved on its underside")
    check(w0b.isInside(App.Vector(3000, 0, z1 + D / 2 - 5), 1e-6, True),
          "course 1 top is round and whole")

    # --- Parameter edits and recompute -----------------------------------------
    ws.Diameter = 300
    ws.CourseHeight = 280
    ws.LogCount = 6
    ws.ProjectionFactor = 1.8
    t0 = time.time()
    doc.recompute()
    log(f"time recompute after edit {time.time() - t0:.2f}s")
    check(validity(walls), "valid after D/H/N/projection edit")
    check(all("Invalid" not in w.State and "Touched" not in w.State for w in walls),
          "no wall invalid or touched")
    total, worst, pairs, tested = interference(walls)
    check(total < TOL_VOLUME, f"zero interference after edit ({total:.4f} mm3)")
    check(not any("3/8 D" in w for w in ws.Warnings), "H=280 D=300: groove within 3/8 D")
    check(not any("ILBA's minimum" in w for w in ws.Warnings),
          "1.8 x 300 projection meets ILBA")

    # --- Save and reopen ----------------------------------------------------------
    path = os.path.join(OUT, "knut_notch.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.NotchType == "Saddle (round notch)", f"NotchType restored ({ws.NotchType})")
    ws.LogCount = 4
    doc.recompute()
    walls = features.walls_of(ws)
    total, _, _, _ = interference(walls)
    check(validity(walls) and all(len(w.Shape.Solids) == 4 for w in walls)
          and total < TOL_VOLUME, "reopen + edit + recompute: valid, no interference")
    App.closeDocument(doc.Name)

    # --- Default house: ILBA compliant, no warnings at all --------------------
    doc = App.newDocument("KnutDefault")
    t0 = time.time()
    ws = features.make_wall_set(doc=doc)
    log(f"time build default house {time.time() - t0:.2f}s")
    log(f"defaults: D {ws.Diameter}, H {ws.CourseHeight}, {ws.ProjectionMode}, "
        f"warnings {list(ws.Warnings)}")
    check(list(ws.Warnings) == [], "default house has zero ILBA warnings")
    walls = features.walls_of(ws)
    check(validity(walls), "default house logs valid")
    total, worst, pairs, tested = interference(walls)
    log(f"default house: interference {total:.4f} mm3 over {tested} tested pairs")
    check(total < TOL_VOLUME, f"default house: zero interference ({total:.4f} mm3)")
    App.closeDocument(doc.Name)

    # --- 60 / 120 degree parallelogram ---------------------------------------------
    doc = App.newDocument("KnutSkew")
    a, b = 6000.0, 4000.0
    pts = [(0, 0), (a, 0), (a + b * 0.5, b * math.sqrt(3) / 2), (b * 0.5, b * math.sqrt(3) / 2)]
    t0 = time.time()
    ws = features.make_wall_set(pts, doc=doc, Diameter=D, CourseHeight=H, LogCount=8)
    log(f"time build parallelogram {time.time() - t0:.2f}s")
    walls = features.walls_of(ws)
    angles = sorted(round(abs(c)) for c in
                    [cr.angle_deg for cr in features.layout_for(ws).corners])
    check(angles == [60, 60, 120, 120], f"corner angles {angles}")
    check(validity(walls), "parallelogram logs valid")
    total, worst, pairs, tested = interference(walls)
    log(f"parallelogram: interference {total:.4f} mm3, worst {worst}, {tested} tested")
    check(total < TOL_VOLUME, f"60/120 plan: zero interference ({total:.4f} mm3)")
    log("warnings:", list(ws.Warnings))
    App.closeDocument(doc.Name)

    log("KNUT_NOTCH_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
out.close()
