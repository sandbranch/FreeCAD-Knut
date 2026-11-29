"""Headless FreeCAD test: sill course (thicker round sill, hewn trapezoid
sill, half sill vs whole sills at different heights) and dovetailed floor
joists (Jonsson 2021).

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_sill_test.py
Output: tests/out/fc_sill_test.txt; success ends with KNUT_SILL_OK.
"""
import math
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_sill_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    D, H = 250.0, 235.0

    def wood(pieces, p, keys=None):
        return any(U.inside(s, p) for k, v in pieces.items()
                   if keys is None or keys(k) for s in v)

    def is_wall(k):
        return isinstance(k[0], int) and k[0] >= 0

    def is_member(k):
        return k[0] == "m"

    # 1. Thicker round sill, saddle notches.
    doc = App.newDocument("RoundSill")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                SillType="Thicker round log")
    log(f"time build {time.time() - t0:.2f}s")
    pieces, plan, lay = U.house_check(log, "round sill", ws)
    Ds = 1.2 * D
    w0 = lay.walls[0]
    s = w0.logs[0]
    check(s.sill and abs(s.top - Ds) < 1e-6, f"whole sill top at {s.top:.1f}")
    check(wood(pieces, (2000, 0, Ds - 2), lambda k: k == (0, 0)), "sill wood near its top")
    check(wood(pieces, (2000, Ds / 2 - 3, Ds / 2), lambda k: k == (0, 0)),
          "sill wider than a wall log (wood 3 mm inside its 150 mm radius)")
    w1 = lay.walls[1]
    check(w1.half_log_start and abs(w1.logs[0].bottom) < 1e-9 and
          abs(w1.logs[0].top - (Ds - H / 2)) < 1e-6, "half sill on the base plane")
    hs = [sol for sol in pieces[(1, 0)]]
    check(abs(min(sol.BoundBox.ZMin for sol in hs)) < 1e-6, "half sill flat on z = 0")
    check(abs(ws.ActualHeight.Value - (lay.height)) < 1e-6 and
          abs(lay.height - (Ds + 4 * H)) < 1e-6, f"wall height {lay.height:.1f} = Ds + 4 H")
    App.closeDocument(doc.Name)

    # 2. Hewn trapezoid sill, saddle notches; then Nordic knut.
    doc = App.newDocument("HewnSill")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                SillType="Hewn trapezoid (Sjömar Fig. 42)")
    pieces, plan, lay = U.house_check(log, "hewn sill (saddle)", ws)
    sec = lay.walls[0].logs[0].section
    wb = 0.75 * 1.4 * D
    check(abs(2 * sec.lateral_at(-sec.below)[0] - wb) < 1e-6, f"flat underside {wb:.1f} wide")
    x = 2000.0
    check(wood(pieces, (x, wb / 2 - 3, 1.0), lambda k: k == (0, 0)) and
          not wood(pieces, (x, wb / 2 + 3, 1.0), lambda k: k == (0, 0)),
          "flat underside edge at half the bottom width")
    zm = sec.below + 60.0  # 60 mm above the axis, measured from the base
    lm = sec.lateral_at(60.0)[0]
    check(lm < wb / 2 - 10, f"sides lean in ({lm:.1f} at 60 mm above the axis)")
    check(wood(pieces, (x, lm - 2, zm), lambda k: k == (0, 0)) and
          not wood(pieces, (x, lm + 2, zm), lambda k: k == (0, 0)),
          "sloped side face where the trapezoid says")
    vol = sum(sol.Volume for sol in pieces[(0, 0)])
    check(vol > 0, f"sill volume {vol / 1e9:.4f} m3")
    ws.NotchType = "Nordic knut (rundknut)"
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "hewn sill (Nordic knut)", ws)
    ws.NotchType = "Enkelhaksknut (tröskel + inhak)"
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "hewn sill (enkelhak)", ws)
    # save / reopen keeps the sill
    path = os.path.join(U.OUT, "sill_reopen.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.SillType.startswith("Hewn") and ws.HalfSill, "reopened: sill settings kept")
    ws.SillDiameter = 320.0
    ws.SillTopWidth = 140.0
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "reopened, sill 320 / top 140", ws)
    App.closeDocument(doc.Name)

    # 3. Whole sills at different heights, on a stepped foundation wall.
    doc = App.newDocument("WholeSills")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                SillType="Thicker round log", HalfSill=False,
                                Foundation="Foundation wall")
    pieces, plan, lay = U.house_check(log, "whole sills at two heights", ws)
    w1 = lay.walls[1]
    check(abs(w1.logs[0].bottom + H / 2) < 1e-6 and w1.logs[0].bottom_cut_z is None,
          "half-start wall's sill is whole, half a course below the base")
    found = [m for m in lay.members if m.kind == "foundation"]
    tops = sorted(round(m.z_range[1], 6) for m in found)
    check(tops == sorted([0.0, -H / 2, 0.0, -H / 2]), f"foundation tops {tops}")
    App.closeDocument(doc.Name)

    # 4. Dovetailed floor joists in the sill seam.
    doc = App.newDocument("DoveJoists")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                SillType="Thicker round log", BeamWalls=[0, 2],
                                FloorJoists=True,
                                JoistJoint="Dovetail (laxstjärt, Jonsson 2021)")
    pieces, plan, lay = U.house_check(log, "dovetail joists", ws)
    js = [m for m in lay.members if m.kind == "joist"]
    check(len(js) == 5 and all(len(m.face) == 12 for m in js), f"{len(js)} dovetailed joists")
    m = js[0]
    xs = [p[0] for p in m.face]
    xc = (min(xs) + max(xs)) / 2
    seam = (lay.walls[0].logs[0].z + lay.walls[0].logs[1].z) / 2
    hw = lay.walls[0].logs[0].half_width
    # At the joist end (outer face of wall 0, y = -hw): full width 150.
    y_end = -hw + 2
    check(wood(pieces, (xc + 75 - 3, y_end, seam), is_member) and
          not wood(pieces, (xc + 75 - 3, y_end, seam), is_wall),
          "tail full width at the end (joist there, no log)")
    # At the neck (one tail length in: the wall axis), 1 inch narrower each side:
    # log wood 3 mm inside the joist's full width.
    y_neck = -2.0
    check(wood(pieces, (xc + 75 - 3, y_neck, seam), is_wall) and
          not wood(pieces, (xc + 75 - 3, y_neck, seam), is_member),
          "neck narrower than the joist: the sill keeps wood there (locks the tail)")
    check(wood(pieces, (xc + 75 - 25.4 - 3, y_neck, seam), is_member),
          "joist wood inside the neck")
    # Inside the house, the joist body is full width again.
    check(wood(pieces, (xc + 75 - 3, 600, seam), is_member), "joist body full width inside")
    # Members in the log list: one row per joist, net = solid volume.
    import Part  # noqa: F401
    from freecad.knut import geometry
    rows = features.log_list(ws)
    jr = [r for r in rows if r.kind == "joist"]
    check(len(jr) == 5 and [r.label for r in jr] == ["J1", "J2", "J3", "J4", "J5"],
          f"log list joist rows {[r.label for r in jr]}")
    vs = [geometry.member_solid(m).Volume for m in js]
    check(all(abs(r.net_volume - v) < 1e-3 for r, v in zip(jr, vs)),
          "joist rows: volume = the joist solid's volume")
    sills = [r for r in rows if r.kind in ("sill", "half sill")]
    check(len(sills) == 4, "log list names the sills")
    sheet = features.make_log_list_sheet(ws, rows)
    found = [sheet.get(f"A{i}") for i in range(1, len(rows) + 20)
             if sheet.getContents(f"A{i}")]
    check("member" in found and "joist" in found, "sheet has the member totals block")
    ws.JoistTailTaper = 80.0
    doc.recompute()
    check(any("housed square" in w for w in ws.Warnings), "too wide a taper falls back")
    App.closeDocument(doc.Name)

    log("KNUT_SILL_OK")
except Exception:
    log("FAIL exception")
    log(traceback.format_exc())
log.f.close()
