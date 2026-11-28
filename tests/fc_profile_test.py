"""Headless FreeCAD test for the log profile system (step 3).

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_profile_test.py
Output: tests/out/fc_profile_test.txt; success ends with KNUT_PROFILE_OK.

Every profile with the notch types valid for it: all logs valid, zero
interference over every overlapping pair, every cut pair in contact,
point probes of the section, save/reopen, edit + recompute.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_profile_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    inside = U.inside
    D, H, W = 250.0, 235.0, 200.0
    R = D / 2

    def house(name, **kw):
        doc = App.newDocument(name)
        kw.setdefault("LogCount", 4)
        t0 = time.time()
        ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, **kw)
        log(f"time build {name} {time.time() - t0:.2f}s")
        return doc, ws

    # --- Round on two sides ------------------------------------------------
    doc, ws = house("TwoSided", Profile="Round on two sides", ProfileWidth=W)
    walls = U.full_check(log, "two-sided saddle", ws)
    by = U.solids(walls)
    z = R + H  # wall 0 (whole start) log 1 axis
    a = by[(0, 1)]
    check(inside(a, (2000, W / 2 - 3, z)) and not inside(a, (2000, W / 2 + 3, z)),
          "two-sided: flat face at W/2 at axis height")
    check(abs(a.BoundBox.YMax - W / 2) < 1e-6 and abs(a.BoundBox.YMin + W / 2) < 1e-6,
          "two-sided: log exactly W wide")
    check(abs(a.BoundBox.ZMax - (z + R)) < 1e-6, "two-sided: round top kept")
    check(not inside(a, (2000, 0, z - R + 5)), "two-sided: groove scribed in the underside")
    check(ws.Warnings == [], "two-sided defaults: no warnings")
    ws.NotchType = "Nordic knut (rundknut)"
    doc.recompute()
    U.full_check(log, "two-sided Nordic", ws)
    check(not any("narrower than the knut neck" in w for w in ws.Warnings),
          "two-sided Nordic: 200 mm faces wider than the 160 mm neck, no warning")
    ws.ProfileWidth = 150
    doc.recompute()
    U.full_check(log, "two-sided 150 Nordic", ws)
    check(any("narrower than the knut neck" in w for w in ws.Warnings),
          "two-sided 150 Nordic: neck wider than the faces warns (Bjork)")
    path = os.path.join(U.OUT, "profile_two_sided.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.Profile == "Round on two sides" and abs(ws.ProfileWidth.Value - 150) < 1e-9,
          "two-sided: profile kept over save/reopen")
    ws.ProfileWidth = W
    ws.NotchType = "Saddle (round notch)"
    doc.recompute()
    U.full_check(log, "two-sided reopened + edited", ws)
    App.closeDocument(doc.Name)

    # --- D-log -------------------------------------------------------------
    doc, ws = house("DLog", Profile="D-log", ProfileWidth=W)
    walls = U.full_check(log, "D-log saddle", ws)
    by = U.solids(walls)
    flat = W - R  # inside face from the axis
    a = by[(0, 1)]  # wall 0 runs +x along y = 0; CCW plan, so inside is +y
    check(inside(a, (2000, flat - 3, z)) and not inside(a, (2000, flat + 3, z)),
          "D-log: flat face on the inside (+y for wall 0)")
    check(inside(a, (2000, -R + 3, z)), "D-log: round outside")
    b = by[(2, 1)]  # wall 2 runs -x along y = 3000: inside is -y
    zb = R + H
    check(inside(b, (2000, 3000 - flat + 3, zb)) and not inside(b, (2000, 3000 - flat - 3, zb)),
          "D-log: flat face on the inside of the opposite wall too")
    App.closeDocument(doc.Name)

    # --- Square / hewn -----------------------------------------------------
    doc, ws = house("Square", Profile="Square / hewn", ProfileWidth=W)
    walls = U.full_check(log, "square box lap", ws)
    plan = features.notch_plan_for(ws)
    check(not [c for c in plan.all_cuts if c.kind == "groove"],
          "square: no grooves (flat on flat)")
    by = U.solids(walls)
    zs = H / 2 + H  # profile height = course height
    a = by[(0, 1)]
    check(abs(a.BoundBox.ZMax - (zs + H / 2)) < 1e-6 and abs(a.BoundBox.ZMin - (zs - H / 2)) < 1e-6,
          "square: H high, courses flat on flat")
    lower = by[(0, 0)]
    check(abs(lower.BoundBox.ZMax - a.BoundBox.ZMin) < 1e-6, "square: log sits on the one below")
    check(inside(a, (2000, W / 2 - 3, zs + H / 2 - 3)), "square: sharp corner (no wane)")
    # Box lap: upper log at corner (4000, 0) hollow below the crossing log's top.
    up = by[(0, 1)]
    check(not inside(up, (4000, 0, zs - H / 2 + 5)) and inside(up, (4000, 0, zs + H / 4 + 5)),
          "square: lap notch in the upper log at the corner, H/2 left")
    check(ws.Warnings == [], "square defaults: no warnings")
    ws.NotchType = "Nordic knut (rundknut)"
    doc.recompute()
    check(any("not valid for the 'square' profile" in w for w in ws.Warnings),
          "square + Nordic: refused with a warning")
    U.full_check(log, "square + Nordic (fell back to by-shape)", ws)
    ws.NotchType = "Saddle (round notch)"
    ws.Wane = True
    doc.recompute()
    walls = U.full_check(log, "square with wane", ws)
    a = U.solids(walls)[(0, 1)]
    check(not inside(a, (2000, W / 2 - 3, zs + H / 2 - 3)), "wane: corner rounded off")
    check(inside(a, (2000, W / 2 - 3, zs)), "wane: flat face at mid height")
    ws.Wane = False
    ws.ProfileHeight = 220
    doc.recompute()
    U.full_check(log, "square 220 high, course 235 (chinking gap)", ws)
    check(any("chinking gap" in w for w in ws.Warnings), "square: chinking gap reported")
    App.closeDocument(doc.Name)

    # --- Switching the profile of an existing round house -------------------
    doc, ws = house("Switch")
    U.full_check(log, "round", ws)
    for p in ("Square / hewn", "D-log", "Round"):
        ws.Profile = p
        doc.recompute()
        U.full_check(log, f"switched to {p}", ws)
    App.closeDocument(doc.Name)

    log("KNUT_PROFILE_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
