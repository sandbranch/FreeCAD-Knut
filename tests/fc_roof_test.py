"""Headless FreeCAD test for gable ends and purlins.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_roof_test.py
Output: tests/out/fc_roof_test.txt; success ends with KNUT_ROOF_OK.
"""
import math
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_roof_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    D, H = 250.0, 235.0

    doc = App.newDocument("Roof")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=8,
                                GableWalls=[1, 3])
    log(f"time build gable house {time.time() - t0:.2f}s")
    pieces, plan, lay = U.house_check(log, "round saddle gables", ws)
    roof = features.roof_of(ws)
    r = lay.roof
    check(roof is not None and roof.NumberOfPurlins == 3, "sync made a roof object, 3 purlins")
    check(abs(ws.RidgeHeight.Value - (D + 7 * H + math.tan(math.radians(27)) * 2000)) < 1e-6,
          f"ridge height {ws.RidgeHeight.Value:.1f}")
    check(abs(ws.ActualHeight.Value - (D + 7 * H)) < 1e-6, "ActualHeight stays the eaves height")
    every = [s for v in pieces.values() for s in v]
    walls = [s for k, v in pieces.items() if k[0] >= 0 for s in v]

    def wood(p, among=None):
        return any(U.inside(s, p) for s in (among or every))

    def roof_z(x, y):
        return min(p.z_at(x, y) for p in r.planes)

    # Gable wall 1 (x = 6000): wood just under the roof planes, none above.
    probes = [(6000, y) for y in (300, 700, 1500, 2500, 3300, 3700)]
    for x, y in probes:
        z = roof_z(x, y)
        check(wood((x, y, z - 15), walls) or wood((x, y, z - 15)),
              f"gable wood 15 mm under the roof at y={y}")
        check(not wood((x, y, z + 1)), f"nothing above the roof plane at y={y}")
    # The gable wall top is above the eaves walls: a gable course at mid gable.
    gz = [lg for lg in lay.walls[1].logs if lg.gable]
    check(len(gz) == 5 and wood((6000, 2000, gz[2].z + 50 if gz[2].z + 50 < 2600 else gz[2].z),
                                 walls), f"{len(gz)} gable courses, wood at mid gable")
    # Purlins: whole through the gable, gable logs notched around them.
    for pu in r.purlins:
        y = pu.start[1]
        ps = pieces[(-1, pu.course)]
        check(len(ps) == 1, f"purlin y={y:.0f} one solid")
        check(U.inside(ps[0], (6000, y, pu.z)) and not wood((6000, y, pu.z), walls),
              f"purlin y={y:.0f} passes through the gable, gable logs cut around it")
        check(U.inside(ps[0], (6000 + D / 2 + 490, y, pu.z)) and
              not U.inside(ps[0], (6000 + D / 2 + 510, y, pu.z)),
              f"purlin y={y:.0f} projects 500 past the gable face")
        top = pu.z + pu.diameter / 2
        check(abs(top + (pu.diameter / 2) * (1 / math.cos(math.radians(27)) - 1)
                  - roof_z(6000, y)) < 1e-6 or pu.start[1] == 2000,
              f"purlin y={y:.0f} touches the roof plane")
    # Eaves walls keep flat tops: the top log at mid wall is whole.
    tz = lay.walls[0].logs[-1]
    check(wood((3000, 0, tz.z + D / 2 - 2), walls), "eaves wall top log uncut at mid wall")
    piece_count = sum(len(v) for k, v in pieces.items() if k[0] in (1, 3))
    log("gable wall pieces", piece_count, "logs", len(lay.walls[1].logs) * 2)

    # Edits: pitch, overhang, purlin count; then roof planes as faces.
    ws.RoofPitch = 35
    ws.GableOverhang = 700
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "pitch 35, overhang 700", ws)
    check(abs(ws.RidgeHeight.Value - (D + 7 * H + math.tan(math.radians(35)) * 2000)) < 1e-6,
          "ridge follows the pitch")
    pu = lay.roof.purlins[0]
    check(abs(max(pu.start[0], pu.end[0]) - (6000 + D / 2 + 700)) < 1e-6,
          "purlins follow the gable overhang")
    roof.ShowRoofPlanes = True
    ws.EavesOverhang = 600
    doc.recompute()
    faces = roof.Shape.Faces
    planes = [f for f in faces if f.Surface.__class__.__name__ == "Plane" and f.Area > 1e6]
    check(len(roof.Shape.Solids) == 3 and len(planes) >= 2, "roof planes shown as faces")
    yb = min(v.Point.y for f in planes for v in f.Vertexes)
    check(abs(yb + D / 2 + 600) < 1e-6, "roof plane reaches the eaves overhang")

    path = os.path.join(U.OUT, "roof_gables.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(list(ws.GableWalls) == [1, 3] and abs(ws.RoofPitch.Value - 35) < 1e-9,
          "gable settings kept over save/reopen")
    ws.PurlinCount = 2
    ws.RidgePurlin = False
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "reopened, 2 side purlins a side, no ridge purlin", ws)
    check(features.roof_of(ws).NumberOfPurlins == 4, "4 purlins after the edit")
    ws.GableWalls = []
    doc.recompute()
    features.sync_walls(ws)
    doc.recompute()
    check(features.roof_of(ws) is None and not any(lg.gable for lg in features.layout_for(ws).logs),
          "gables removed: no gable courses, roof object gone")
    App.closeDocument(doc.Name)

    # Nordic knut house with gables on the long walls (whole-start walls).
    doc = App.newDocument("RoofNordic")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6,
                                NotchType="Nordic knut (rundknut)", GableWalls=[0, 2],
                                RoofPitch=30)
    U.house_check(log, "Nordic knut, gables on the whole-start walls", ws)
    App.closeDocument(doc.Name)

    # Square hewn house, dovetails, gables.
    doc = App.newDocument("RoofSquare")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6,
                                Profile="Square / hewn", NotchType="Dovetail (full)",
                                GableWalls=[1, 3], PurlinDiameter=200)
    U.house_check(log, "square dovetail gables", ws)
    App.closeDocument(doc.Name)
    log("KNUT_ROOF_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
