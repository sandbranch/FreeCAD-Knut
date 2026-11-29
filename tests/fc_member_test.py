"""Headless FreeCAD test: purlin necks and seams, roof deck (boards,
rafters), floor joists, ceiling beams, foundation, D-log interior walls,
and opening a file saved before these existed.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_member_test.py
Output: tests/out/fc_member_test.txt; success ends with KNUT_MEMBER_OK.
"""
import math
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_member_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features, roof as R
    from freecad.knut.layout import rectangle

    D, H = 250.0, 235.0

    def wood(pieces, p, keys=None):
        return any(U.inside(s, p) for k, v in pieces.items()
                   if keys is None or keys(k) for s in v)

    def is_wall(k):
        return isinstance(k[0], int) and k[0] >= 0

    def is_purlin(k):
        return k[0] == R.PURLIN_WALL

    def is_member(k):
        return k[0] == "m"

    # 1. Gable house with the defaults: seam purlins, squared necks.
    doc = App.newDocument("Necks")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=8, GableWalls=[1, 3])
    log(f"time build {time.time() - t0:.2f}s")
    pieces, plan, lay = U.house_check(log, "seam purlins with necks", ws)
    r = lay.roof
    B, H2 = r.neck
    check(abs(B - 110) < 1e-9 and abs(H2 - 132) < 1e-9, f"neck {B} x {H2}")
    g = lay.walls[1].logs
    seams = [(g[k].z + g[k + 1].z) / 2 for k in range(len(g) - 1)]
    for pu, lab in zip(r.purlins, r.purlin_labels):
        y, z = pu.start[1], pu.z
        if lab.startswith("side"):
            check(any(abs(z - s) < 1e-6 for s in seams), f"{lab}: axis on a gable seam")
        x = 6000.0  # gable wall 1 axis
        k = (-1, pu.course)
        check(wood(pieces, (x, y + B / 2 - 5, z), lambda q: q == k),
              f"{lab}: purlin wood in the neck")
        check(not wood(pieces, (x, y + B / 2 + 5, z), lambda q: q == k) and
              wood(pieces, (x, y + B / 2 + 5, z), is_wall),
              f"{lab}: outside the neck the gable log keeps its wood")
        check(not wood(pieces, (x, y, z + H2 / 2 + 5), lambda q: q == k) and
              wood(pieces, (x, y, z + H2 / 2 + 5), is_wall),
              f"{lab}: above the neck the gable log keeps its wood")
        check(wood(pieces, (x + D / 2 + 20, y + B / 2 + 5, z), lambda q: q == k),
              f"{lab}: full round purlin just outside the gable face")
    check(features.roof_of(ws).NumberOfPurlins == len(r.purlins), "roof object purlins")
    log("purlins", list(zip(r.purlin_labels, [round(p.z, 1) for p in r.purlins])))

    # Whole-purlin joint still available.
    ws.PurlinJoint = "Whole purlin (scribed)"
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "whole purlin joint", ws)
    pu = lay.roof.purlins[0]
    check(not wood(pieces, (6000, pu.start[1] + 90, pu.z), is_wall),
          "whole joint: gable cut round the full purlin")
    App.closeDocument(doc.Name)

    # 2. Reistro boards on the purlins.
    doc = App.newDocument("Boards")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6, GableWalls=[1, 3],
                                RoofDeck="Boards on purlins (reistro)")
    pieces, plan, lay = U.house_check(log, "reistro boards", ws)
    r = lay.roof
    nb = len(r.deck)
    check(nb > 0 and all(m.kind == "board" for m in r.deck), f"{nb} boards")
    pa = r.planes[0]
    t = 35.0 / math.cos(math.radians(27))
    for d in (-300, 500, 1200):
        x, y = 2500.0, pa.point[1] + d * pa.normal[1]
        z = pa.z_at(x, y)
        check(wood(pieces, (x, y, z + t / 2), is_member) and
              not wood(pieces, (x, y, z + t + 1)), f"board layer on the plane at d={d}")
    # Eaves log 0 (y = 0) outer top: proud of the plane, cut away under the boards.
    top = lay.walls[0].logs[-1]
    zc = top.z
    yo = -60.0
    zp = pa.z_at(2500, yo)
    check(zc + math.sqrt(125 ** 2 - 60 ** 2) > zp + 5, "eaves log would stand proud here")
    check(not wood(pieces, (2500, yo, zp + 2), is_wall) and wood(pieces, (2500, yo, zp + 2),
                                                                  is_member),
          "boards let into the eaves log (wood above the plane removed, board there)")
    check(wood(pieces, (2500, yo, zp - 3), is_wall), "eaves log wood just under the plane")
    # Every purlin carries the boards (touches them).
    import Part
    bs = Part.makeCompound([geometry_s for k, v in pieces.items() if is_member(k)
                            for geometry_s in v])
    for pu in r.purlins:
        dist = pieces[(-1, pu.course)][0].distToShape(bs)[0]
        check(dist < 1e-6, f"purlin {pu.course} touches the boards ({dist:.1e})")
    App.closeDocument(doc.Name)

    # 3. Rafters on the purlins (ås-sparrtak).
    doc = App.newDocument("Rafters")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6, GableWalls=[1, 3],
                                RoofDeck="Rafters on purlins (ås-sparrtak)")
    pieces, plan, lay = U.house_check(log, "rafters", ws)
    r = lay.roof
    raf = r.deck
    check(raf and all(m.kind == "rafter" for m in raf), f"{len(raf)} rafters")
    ms = Part.makeCompound([s for k, v in pieces.items() if is_member(k) for s in v])
    for pu in r.purlins:
        dist = pieces[(-1, pu.course)][0].distToShape(ms)[0]
        check(dist < 1e-6, f"purlin {pu.course} carries the rafters ({dist:.1e})")
    # Notch (urtag) in the eaves log under a rafter, wood between rafters.
    m0 = [m for m in raf if "wall 0" in m.label]
    xm = m0[0].face[0][0] + 75 / 2
    xb = (m0[0].face[0][0] + 75 + m0[1].face[0][0]) / 2
    pa = r.planes[0]
    zb = pa.z_at(xm, -60) - 150 / math.cos(math.radians(27))  # rafter underside
    check(not wood(pieces, (xm, -60, zb + 2), is_wall) and wood(pieces, (xm, -60, zb + 2),
                                                                is_member),
          "rafter notched into the eaves log")
    check(wood(pieces, (xb, -60, zb + 2), is_wall), "eaves log whole between rafters")
    gtop = max(s.BoundBox.ZMax for k, v in pieces.items() if k[0] == 1 for s in v)
    check(abs(gtop - r.ridge_z) < 60, f"gable reaches up to the ridge ({gtop:.0f} vs "
          f"{r.ridge_z:.0f})")
    App.closeDocument(doc.Name)

    # 4. Floor joists, ceiling beams, foundation wall; save, reopen, edit.
    doc = App.newDocument("Floor")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=8, BeamWalls=[0, 2],
                                FloorJoists=True, CeilingBeams=True, Foundation="Foundation wall")
    pieces, plan, lay = U.house_check(log, "joists, ceiling beams, foundation", ws)
    mo = features.members_of(ws)
    check(mo is not None and mo.NumberOfJoists == 7 and mo.NumberOfCeilingBeams == 7,
          "members object counts")
    js = [m for m in lay.members if m.kind == "joist"]
    x = sum(q[0] for q in js[0].face) / 4
    w0 = lay.walls[0].logs
    seam = (w0[0].z + w0[1].z) / 2
    check(wood(pieces, (x, 0, seam), is_member) and not wood(pieces, (x, 0, seam), is_wall),
          "joist passes through the sill seam, sill and course 1 cut round it")
    check(wood(pieces, (x + 120, 0, seam - 50), is_wall), "sill wood beside the joist")
    check(wood(pieces, (x, -D / 2 + 2, seam), is_member), "through joist end at the outer face")
    check(not wood(pieces, (x, -D / 2 - 2, seam)), "nothing past the outer face")
    cz = (w0[-2].z + w0[-1].z) / 2
    cs = [m for m in lay.members if m.kind == "ceiling beam"]
    xc = sum(q[0] for q in cs[0].face) / 4
    check(wood(pieces, (xc, 2000, cz), is_member) and wood(pieces, (xc, 0, cz), is_member)
          and not wood(pieces, (xc, 0, cz), is_wall), "ceiling beam under the top log")
    check(wood(pieces, (3000, 0, -150), is_member) and wood(pieces, (0, 0, -150), is_member),
          "foundation under the walls and the corner")
    check(not wood(pieces, (3000, -D / 2 + 20, -150)), "foundation set back 30 mm")
    path = os.path.join(U.OUT, "member_floor.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.FloorJoists and ws.Foundation == "Foundation wall", "floor settings kept")
    ws.JoistSpacing = 600
    ws.JoistEnds = "Housed to the wall axis"
    ws.Foundation = "Corner stones"
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "reopened: spacing 600, housed, stones", ws)
    check(features.members_of(ws).NumberOfJoists == 10, "10 joists at 600")
    check(not wood(pieces, (x, -50, seam), is_member), "housed joists stop at the axis")
    ws.FloorJoists = False
    ws.CeilingBeams = False
    ws.Foundation = "None"
    doc.recompute()
    features.sync_walls(ws)
    doc.recompute()
    check(features.members_of(ws) is None, "members object removed when none are left")
    App.closeDocument(doc.Name)

    # 5. D-log house with an interior wall: flat on both sides.
    doc = App.newDocument("DlogInterior")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=5, Profile="D-log",
                                interior=[((3000, 0), (3000, 4000))])
    pieces, plan, lay = U.house_check(log, "D-log with a flat-sided interior wall", ws)
    iw = lay.walls[4].logs[2]
    for side in (-1, 1):
        check(wood(pieces, (3000 + side * 98, 2000, iw.z), lambda k: k == (4, 2)) and
              not wood(pieces, (3000 + side * 102, 2000, iw.z), lambda k: k == (4, 2)),
              f"interior wall face flat at {side * 100:+.0f}")
    ow = lay.walls[0].logs[2]
    check(wood(pieces, (3000 + 1000, -120, ow.z), lambda k: k == (0, 2)) and
          not wood(pieces, (4000, 80, ow.z), lambda k: k == (0, 2)),
          "outer wall: round outside, flat inside at 75")
    App.closeDocument(doc.Name)

    # 6. A file saved by the code before this session (af5796d): necks,
    #    seams, deck and interior section stay as they were.
    src = os.path.join(U.ROOT, "tests", "data", "step3_roof_dlog.FCStd")
    doc = App.openDocument(src)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.PurlinCourses == 0 and ws.PurlinJoint == "Whole purlin (scribed)" and
          ws.RoofDeck == "None" and ws.InteriorSection == "Same as outer walls",
          "old file: new properties take the old behaviour")
    lay = features.layout_for(ws)
    check([round(p.start[1], 3) for p in lay.purlins] == [750.0, 1500.0, 2250.0] and
          abs(ws.EavesOverhang.Value - 500) < 1e-9 and
          abs(ws.PurlinDiameter.Value - 250) < 1e-9,
          "old file: purlin positions and stored defaults unchanged")
    sec = lay.walls[4].logs[1].section
    check(sec.kind == "dlog" and abs(sec.left - 75) < 1e-9, "old file: interior D-log as before")
    doc.recompute()
    U.house_check(log, "old file recomputed", ws)
    App.closeDocument(doc.Name)
    log("KNUT_MEMBER_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
