"""Headless FreeCAD test: chamfered purlin necks in round gable logs
(Sjömar Fig. 98 B), interior walls rising into the roof as gables, boards
on top of the rafters.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_roof2_test.py
Output: tests/out/fc_roof2_test.txt; success ends with KNUT_ROOF2_OK.
"""
import math
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_roof2_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    def wood(pieces, p, keys=None):
        return any(U.inside(s, p) for k, v in pieces.items()
                   if keys is None or keys(k) for s in v)

    def is_wall(k):
        return isinstance(k[0], int) and k[0] >= 0

    def is_member(k):
        return k[0] == "m"

    # 1. Chamfered necks.
    doc = App.newDocument("Chamfer")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=8, GableWalls=[1, 3],
                                PurlinJoint="Chamfered neck, round gable logs (Sjömar Fig. 98 B)")
    log(f"time build {time.time() - t0:.2f}s")
    pieces, plan, lay = U.house_check(log, "chamfered necks", ws)
    r = lay.roof
    B, H2 = r.neck
    top = r.neck_top
    x = 6000.0
    for pu, lab in zip(r.purlins, r.purlin_labels):
        y, z = pu.start[1], pu.z
        k = (-1, pu.course)
        mine = (lambda q, k=k: q == k)
        check(wood(pieces, (x, y, z), mine) and wood(pieces, (x, y + B / 2 - 3, z), mine),
              f"{lab}: purlin wood at the neck's middle, out to its width")
        # Chamfer: near the top, the purlin keeps only the hexagon.
        v = H2 / 2 - 20
        half = top / 2 + (B / 2 - top / 2) * (20 / (H2 / 2))
        u = half + 2
        check(math.hypot(u, v) < pu.diameter / 2 - 5, "probe inside the raw purlin")
        check(not wood(pieces, (x, y + u, z + v), mine) and
              wood(pieces, (x, y + u, z + v), is_wall),
              f"{lab}: chamfered off above the neck flank, gable wood there")
        check(wood(pieces, (x, y + half - 2, z + v), mine), f"{lab}: hexagon wood inside")
        check(wood(pieces, (x + 125 + 20, y + u, z + v), mine),
              f"{lab}: full round purlin outside the gable")
    App.closeDocument(doc.Name)

    # 2. An interior gable (boards on the purlins).
    doc = App.newDocument("InteriorGable")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6, GableWalls=[1, 3],
                                interior=[((2500, 0), (2500, 4000))], InteriorGables=True,
                                RoofDeck="Boards on purlins (reistro)")
    pieces, plan, lay = U.house_check(log, "interior gable with reistro", ws)
    r = lay.roof
    check(r.interior_gables == [4], "wall 4 is an interior gable")

    def roof_z(x, y):
        return min(p.z_at(x, y) for p in r.planes)

    for y in (600.0, 1400.0, 2000.0, 2600.0, 3400.0):
        z = roof_z(2500, y)
        check(wood(pieces, (2500, y, z - 15), lambda k: k[0] == 4) and
              not wood(pieces, (2500, y, z + 1), is_wall),
              f"interior gable wood 15 mm under the roof at y={y:.0f}, none above")
        check(wood(pieces, (2500, y, z + 10), is_member), f"boards over it at y={y:.0f}")
    check(not any("underside" in w for w in ws.Warnings), "no purlin overlap warnings")
    path = os.path.join(U.OUT, "roof2_reopen.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.InteriorGables and not ws.RafterBoards, "reopened: settings kept")
    ws.RoofDeck = "Rafters on purlins (ås-sparrtak)"
    ws.RafterBoards = True
    doc.recompute()
    features.sync_walls(ws)
    doc.recompute()

    # 3. Rafters with boards on top, over the interior gable.
    pieces, plan, lay = U.house_check(log, "rafters, boards on them, interior gable", ws)
    r = lay.roof
    raf = [m for m in r.deck if m.kind == "rafter"]
    bds = [m for m in r.deck if m.kind == "board"]
    check(raf and bds, f"{len(raf)} rafters, {len(bds)} boards on them")
    rise = 150.0 / math.cos(math.radians(27))
    m0 = [m for m in raf if "wall 0" in m.label][2]
    xm = sum(p[0] for p in m0.face) / 4 + 75 / 2
    y = 1200.0
    z = roof_z(xm, y)
    check(wood(pieces, (xm, y, z - 10), is_member) and wood(pieces, (xm, y, z + 10), is_member),
          "rafter under the plane, board on it")
    zi = roof_z(2500, y) - rise
    check(wood(pieces, (2500, y, zi - 5), lambda k: k[0] == 4) and
          not wood(pieces, (2500, y, zi + 5), is_wall),
          "interior gable stops at the rafters' undersides")
    import Part
    ms = [s for k, v in pieces.items() if is_member(k) for s in v]
    rs = Part.makeCompound([s for m, s in zip(lay.members + r.deck, ms) if m.kind == "rafter"])
    gi = Part.makeCompound([s for k, v in pieces.items() if k[0] == 4 for s in v])
    d = gi.distToShape(rs)[0]
    check(d < 1e-6, f"rafters rest on the interior gable ({d:.1e})")
    App.closeDocument(doc.Name)
    log("KNUT_ROOF2_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
