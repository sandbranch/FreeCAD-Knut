"""Headless FreeCAD test for openings (doors/windows) and T-junctions.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_feature_test.py
Output: tests/out/fc_feature_test.txt; success ends with KNUT_FEATURE_OK.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_feature_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    D, H = 250.0, 235.0

    def any_inside(walls, p):
        return [k for k, s in U.all_solids(walls) if U.inside(s, p)]

    def opening_check(name, ws):
        walls = features.walls_of(ws)
        check(U.validity(walls), f"{name}: every log piece a valid single-shell solid")
        total, worst, tested = U.interference(walls)
        log(f"{name}: interference {total:.4f} mm3 over {tested} pairs, worst {worst}")
        check(total < U.TOL_VOLUME, f"{name}: zero interference")
        log(f"{name}: warnings {list(ws.Warnings)}")
        return walls

    # --- Openings in a round house ------------------------------------------
    doc = App.newDocument("Openings")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=12)
    t0 = time.time()
    door = features.make_opening(ws, wall=0, offset=2000, width=900, sill=0, height=2000,
                                 kind="Door", slot_width=38, slot_depth=100)
    win = features.make_opening(ws, wall=1, offset=1500, width=1000, sill=800, height=1100)
    log(f"time openings recompute {time.time() - t0:.2f}s")
    walls = opening_check("round + door + window", ws)
    n0 = len(walls[0].Shape.Solids)
    cut_logs = [lg for lg in features.layout_for(ws).walls[0].logs if lg.top <= 2000]
    log("wall 0 solids", n0, "logs cut through by the door", len(cut_logs))
    check(n0 == 12 + len(cut_logs), "door splits every log it crosses into two pieces")
    check(not any_inside(walls, (2450, 0, 1000)), "door: open at mid height")
    check(not any_inside(walls, (2450, 0, 50)), "door: open at the bottom")
    check(any_inside(walls, (1800, 0, 1000)) and any_inside(walls, (3100, 0, 1000)),
          "door: wall beside the jambs")
    check(any_inside(walls, (2450, 0, 2200)), "door: header log above")
    check(not any_inside(walls, (1950, 0, 1000)), "door: jamb slot open on the axis")
    check(any_inside(walls, (1950, 40, 1000)), "door: wood beside the 38 mm slot")
    check(any_inside(walls, (1880, 0, 1000)), "door: slot only 100 mm deep")
    check(not any_inside(walls, (6000, 2000, 1300)), "window: open")
    check(any_inside(walls, (6000, 2000, 500)) and any_inside(walls, (6000, 2000, 2100)),
          "window: wall below and above")
    door.Width = 1200
    doc.recompute()
    walls = opening_check("door widened to 1200", ws)
    check(not any_inside(walls, (3100, 0, 1000)), "door edit: wider opening after recompute")
    path = os.path.join(U.OUT, "feature_openings.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(len(ws.Openings) == 2 and ws.Openings[0].Width.Value == 1200,
          "openings kept over save/reopen")
    ws.Openings[1].SillHeight = 600
    doc.recompute()
    walls = opening_check("reopened + window lowered", ws)
    check(not any_inside(walls, (6000, 2000, 700)), "window edit after reopen applied")
    check(any("keep only 12 mm below" in w for w in ws.Warnings),
          "12 mm sliver under the window reported")
    z0, z1 = 600.0, 600.0 + 1100.0
    through = [lg for lg in features.layout_for(ws).walls[1].logs
               if lg.top > z0 and lg.bottom < z1 and lg.bottom >= z0 - 40 and lg.top <= z1 + 40]
    log("wall 1 solids", len(walls[1].Shape.Solids), "logs cut through", len(through),
        [lg.course for lg in through])
    check(3 in [lg.course for lg in through] and len(walls[1].Shape.Solids) == 12 + len(through),
          "sliver below the minimum residue cut through (K3): log 3 in two pieces")
    ws.Openings = [ws.Openings[0]]
    doc.recompute()
    walls = features.walls_of(ws)
    check(any_inside(walls, (6000, 2000, 1300)), "window removed from the list: wall closed")
    App.closeDocument(doc.Name)

    # --- Square dovetailed house with a window --------------------------------
    doc = App.newDocument("OpeningsSquare")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=8,
                                Profile="Square / hewn", NotchType="Dovetail (full)")
    features.make_opening(ws, wall=2, offset=1500, width=1000, sill=2 * H, height=4 * H,
                          slot_width=50, slot_depth=50)
    walls = opening_check("square dovetail + window on course lines", ws)
    check(not any("keep only" in w for w in ws.Warnings), "course-line window: no slivers")
    App.closeDocument(doc.Name)

    # --- T-junctions -----------------------------------------------------------
    doc = App.newDocument("Tees")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=6,
                                interior=[((3000, 0), (3000, 4000))])
    log(f"time build house with interior wall {time.time() - t0:.2f}s")
    walls = U.full_check(log, "through tee", ws)
    check(len(walls) == 5, "interior wall is wall 4")
    t = walls[4].Shape
    check(abs(t.BoundBox.YMin + (D / 2 + 230)) < 1e-6 and abs(t.BoundBox.YMax - 4000 - D / 2 - 230) < 1e-6,
          "through tee: interior logs project past both outer walls")
    lay = features.layout_for(ws)
    check(lay.walls[4].half_log_start != lay.walls[0].half_log_start,
          "interior wall half a course off its host")
    host = U.solids(walls)[(0, 2)]
    zc = lay.walls[0].logs[2].z
    check(not U.inside(host, (3000, 0, zc - D / 2 + 10)), "host log notched at the junction")
    check(U.inside(host, (2000, 0, zc - D / 2 + 20)), "host log whole away from the junction")
    ws.TeeJoint = "Blind"
    doc.recompute()
    walls = U.full_check(log, "blind tee", ws)
    t = walls[4].Shape
    check(abs(t.BoundBox.YMin) < D / 2 + 1e-6 and abs(t.BoundBox.YMax - 4000) < D / 2 + 1e-6,
          "blind tee: interior logs end at the host axes (rounded ends inside the hosts)")
    check(all(s.BoundBox.YMin > -D / 2 - 1e-6 for s in t.Solids), "blind tee: nothing outside")
    # Add a second interior wall: one more wall object needs sync (outside recompute).
    ws.InteriorWalls = list(ws.InteriorWalls) + [App.Vector(3000, 2000, 0), App.Vector(6000, 2000, 0)]
    doc.recompute()
    features.sync_walls(ws)
    doc.recompute()
    walls = U.full_check(log, "two interior walls (tee on a tee)", ws)
    check(len(walls) == 6, "sync added the second interior wall")
    path = os.path.join(U.OUT, "feature_tees.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(len(ws.InteriorWalls) == 4 and ws.TeeJoint == "Blind", "interior walls kept over reopen")
    ws.InteriorWalls = [App.Vector(2500, 0, 0), App.Vector(2500, 4000, 0),
                        App.Vector(2500, 2000, 0), App.Vector(6000, 2000, 0)]
    ws.TeeJoint = "Through"
    doc.recompute()
    U.full_check(log, "reopened, interior walls moved, through", ws)
    ws.NotchType = "Nordic knut (rundknut)"
    doc.recompute()
    U.full_check(log, "Nordic tees", ws)
    App.closeDocument(doc.Name)

    doc = App.newDocument("TeesSquare")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6,
                                Profile="Square / hewn", NotchType="Dovetail (full)",
                                interior=[((2500, 0), (2500, 4000))])
    U.full_check(log, "square dovetail house, interior wall by shape", ws)
    check(any("cannot pass through" in w for w in ws.Warnings), "dovetail through tee falls back with a warning")
    App.closeDocument(doc.Name)

    # --- Opening in an interior wall, with bucks and settling space ----------
    doc = App.newDocument("InteriorDoor")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=12,
                                interior=[((3000, 0), (3000, 4000))])
    d = features.make_opening(ws, wall=4, offset=1500, width=1000, sill=0, height=2000,
                              kind="Door", slot_width=50, slot_depth=100, auto_settling=True,
                              buck=45)
    pieces, plan, lay = U.house_check(log, "interior wall door with bucks", ws)
    check(not any("settling" in w for w in ws.Warnings), "auto settling: no settling warning")
    bucks = features.bucks_of(ws)
    check(bucks is not None and len(bucks.Shape.Solids) == 2 and
          all(s.isValid() for s in bucks.Shape.Solids), "two valid buck solids")
    logs = [s for v in pieces.values() for s in v]
    clash = sum(b.common(s).Volume for b in bucks.Shape.Solids for s in logs
                if b.BoundBox.intersect(s.BoundBox))
    log(f"bucks vs logs common volume {clash:.4f} mm3")
    check(clash < U.TOL_VOLUME, "bucks do not overlap any log")
    gap = max(min(b.distToShape(s)[0] for s in logs if b.BoundBox.intersect(s.BoundBox))
              for b in bucks.Shape.Solids)
    check(gap < 1e-6, "each buck touches the logs (comb in the slot)")

    def wood(p):
        return any(U.inside(s, p) for s in logs)

    def buck(p):
        return any(U.inside(s, p) for s in bucks.Shape.Solids)

    check(buck((3000, 1500 - 50, 1000)) and buck((3000, 1500 + 20, 1000)),
          "buck comb in the slot and flange inside the opening")
    check(not buck((3000, 1500 + 60, 1000)) and not wood((3000, 2000, 1000)),
          "clear opening beyond the flange")
    check(not wood((3000, 2000, 2050)) and not buck((3000, 1500 + 20, 2030)),
          "settling space (3 % = 60 mm) open above the frame")
    check(wood((3000, 2000, 2060 + 120)) or wood((3000, 2000, 2300)), "header above")
    d.AutoSettling = False
    d.SettlingSpace = 0
    doc.recompute()
    check(any("settling space 0 mm" in w for w in ws.Warnings), "no settling space: warned")
    d.BuckThickness = 0
    features.sync_bucks(ws)
    doc.recompute()
    check(features.bucks_of(ws) is None, "bucks off: object removed by sync")
    App.closeDocument(doc.Name)

    log("KNUT_FEATURE_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
