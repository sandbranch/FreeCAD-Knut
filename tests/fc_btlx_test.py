"""Headless FreeCAD test: BTLx export checked against the OCCT solids.

For every exported processing the region its reader rebuilds is compared
with the finished log: a Lap's box holds no wood of it and does hold wood
of the raw log, a JackRafterCut leaves the piece on its kept side, every
piece lies inside its part's stock box, and for every part whose only
NotExported note is its section, the raw log inside the stock box minus
the processings has exactly the finished piece's volume. The written files
are validated against the BTLx 2.3.1 schema afterwards on the host
(tests/validate_btlx.py; FreeCAD's Python has no lxml).

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_btlx_test.py
Output: tests/out/fc_btlx_test.txt; success ends with KNUT_BTLX_OK.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_btlx_test")
check = log.check

try:
    import FreeCAD as App
    import Part

    U.setup_path()
    from freecad.knut import btlx, features, geometry, notches
    from freecad.knut.layout import rectangle

    H = 235.0

    def V(p):
        return App.Vector(p.x, p.y, p.z)

    def part_box(pe, rng):
        """A box given in part coordinates, as a world solid."""
        (x0, x1), (y0, y1), (z0, z1) = rng
        p = pe.part
        b = Part.makeBox(x1 - x0, y1 - y0, z1 - z0, App.Vector(x0, y0, z0))
        X, Y, Z, o = p.X, p.Y, p.Z, p.origin
        m = App.Matrix(X.x, Y.x, Z.x, o.x, X.y, Y.y, Z.y, o.y, X.z, Y.z, Z.z, o.z, 0, 0, 0, 1)
        b.transformShape(m, False)
        return b

    def stock(pe):
        return part_box(pe, pe.part.box)

    def lap_solid(pe, prm):
        pts = btlx.lap_box_from_params(pe.part, prm["side"], prm["Orientation"],
                                       prm["StartX"], prm["StartY"], prm["Angle"], 90.0, 0.0,
                                       prm["Length"], prm["Width"], prm["Depth"],
                                       limited_front='FaceLimitedFront="yes"' in
                                       prm["MachiningLimits"])
        rng = btlx.aabb(pts, 1e-5)
        assert rng is not None, "lap is not square to the part"
        return part_box(pe, rng)

    def jack(pe, prm):
        q, n = btlx.jack_plane_from_params(pe.part, prm["side"], prm["Orientation"],
                                           prm["StartX"], prm["Angle"], prm["Inclination"])
        p = pe.part
        return V(p.to_world(q)), V(p.X * n.x + p.Y * n.y + p.Z * n.z)

    def half_space(point, normal, size=4.0e4):
        """A big box on the cut-off side of a plane."""
        n = App.Vector(normal)
        n.normalize()
        rot = App.Rotation(App.Vector(0, 0, 1), n)
        b = Part.makeBox(size, size, size, App.Vector(-size / 2, -size / 2, 0))
        b.Placement = App.Placement(point, rot)
        return geometry.baked(b)

    def verify(name, ws, parts):
        lay = features.layout_for(ws)
        plan = features.notch_plan_for(ws, lay)
        by_key = {notches.key(lg): lg for lg in lay.all_logs}
        # Map each log part to its finished piece: log key from the name.
        fin = {}
        for k, lg in by_key.items():
            sols = geometry.notched_log_solid(lg, plan, by_key).Solids
            base = f"P{lg.course + 1}" if lg.wall < 0 else f"W{lg.wall}-{lg.course + 1:02d}"
            if len(sols) == 1:
                fin[base] = (lg, sols[0])
            else:
                start, d, _n = geometry._frame(lg)
                sols = sorted(sols, key=lambda s: min((v.Point - start).dot(d)
                                                      for v in s.Vertexes))
                for i, s in enumerate(sols):
                    fin[base + "abcdefghijklmnop"[i]] = (lg, s)
        n_lap = n_jack = n_exact = 0
        bad = []
        for pe in parts:
            if pe.part.name not in fin:
                continue
            lg, sol = fin[pe.part.name]
            box = stock(pe)
            out = sol.cut(box).Volume
            if out > 1e-3:
                bad.append(f"{pe.part.name}: {out:.3f} mm3 outside its stock")
            raw = geometry.log_solid(lg).common(box)
            tools = []
            for kind, prm, label in pe.processings:
                if kind == "Lap":
                    n_lap += 1
                    ls = lap_solid(pe, prm)
                    left = sol.common(ls).Volume
                    if left > 1e-3:
                        bad.append(f"{pe.part.name} {label}: {left:.3f} mm3 wood in the lap")
                    if raw.common(ls).Volume < 1.0:
                        bad.append(f"{pe.part.name} {label}: lap removes nothing")
                    tools.append(ls)
                elif kind == "JackRafterCut":
                    n_jack += 1
                    q, nn = jack(pe, prm)
                    over = max((v.Point - q).dot(nn) / nn.Length for v in sol.Vertexes)
                    if over > 1e-6:
                        bad.append(f"{pe.part.name} {label}: wood {over:.2e} past the cut")
                    tools.append(half_space(q, nn))
            only_section = all("section (the part is its bounding box)" in s
                               for s in pe.skipped)
            if only_section:
                rest = raw.cut(tools) if tools else raw
                dv = abs(rest.Volume - sol.Volume)
                n_exact += 1
                if dv > 1.0:
                    bad.append(f"{pe.part.name}: raw minus processings differs by "
                               f"{dv:.2f} mm3 from the finished piece")
        for b in bad[:20]:
            log("  ", b)
        check(not bad, f"{name}: {n_lap} laps and {n_jack} jack cuts agree with the solids, "
              f"{n_exact} parts rebuilt exactly from stock and processings")
        return n_lap, n_jack, n_exact

    # 1. Square (hewn) house cut by shape, gables with necked purlins, floor
    #    joists, rafters, a door with jamb slots and bucks, a window.
    doc = App.newDocument("BtlxSquare")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=7,
                                Profile="Square / hewn", ProfileWidth=200.0,
                                GableWalls=[1, 3], BeamWalls=[0, 2], FloorJoists=True,
                                RoofDeck="Rafters on purlins (ås-sparrtak)")
    features.make_opening(ws, wall=0, offset=1200, width=900, sill=0, height=5 * H - 60,
                          kind="Door", slot_width=38, slot_depth=100, settling=60, buck=50)
    features.make_opening(ws, wall=2, offset=1500, width=1000, sill=2 * H + 40,
                          height=2 * H - 80, kind="Window")
    log(f"time build {time.time() - t0:.2f}s")
    parts = features.btlx_parts(ws)
    s = btlx.summary(parts)
    log("summary", s)
    check(s.get("Lap", 0) > 50 and s.get("JackRafterCut", 0) > 10, "laps and jack cuts")
    n_lap, n_jack, n_exact = verify("square house", ws, parts)
    check(n_exact > 20, f"{n_exact} parts rebuilt exactly")
    door = [pe for pe in parts if pe.part.name.endswith("a") and pe.group == "wall 0"]
    check(len(door) >= 4, f"door splits logs into pieces ({len(door)} 'a' pieces)")
    win = [pe for pe in parts if pe.group == "wall 2" and
           any(lab == "opening" for _k, _p, lab in pe.processings)]
    check(len(win) == 2, f"window sill and head as laps in two logs ({len(win)})")
    path = os.path.join(U.OUT, "knut_square.btlx")
    features.export_btlx(ws, path, parts)
    check(os.path.getsize(path) > 1000, "BTLx file written")
    rows = features.log_list(ws)
    nlogs = sum(len(v) for v in [[pe] for pe in parts if pe.kind not in
                                 ("joist", "ceiling beam", "rafter", "board", "buck")])
    log(f"log parts {nlogs}, log list rows {len(rows)}")
    App.closeDocument(doc.Name)

    # 2. Round house, Nordic knut, gables with reistro: little maps, the rest
    #    is listed; the roof cuts and purlin necks still verify.
    doc = App.newDocument("BtlxRound")
    ws = features.make_wall_set(rectangle(5000, 4000), doc=doc, LogCount=6,
                                NotchType="Nordic knut (rundknut)", GableWalls=[1, 3],
                                RoofDeck="Boards on purlins (reistro)")
    parts = features.btlx_parts(ws)
    log("summary", btlx.summary(parts))
    verify("round Nordic house", ws, parts)
    text = btlx.to_xml("round", parts)
    check("Nordic knut neck (hexagonal)" in text and "lateral groove (scribed)" in text and
          "round section" in text, "NotExported lists the knut, grooves and the section")
    pur = [pe for pe in parts if pe.kind == "purlin"]
    check(pur and all(pe.skipped == ["round section (the part is its bounding box)"]
                      for pe in pur), "purlins: only the round section is not exported")
    features.export_btlx(ws, os.path.join(U.OUT, "knut_round.btlx"), parts)
    App.closeDocument(doc.Name)

    # 3. Hewn sill house with dovetailed joists and a saddle notch.
    doc = App.newDocument("BtlxSill")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                SillType="Hewn trapezoid (Sjömar Fig. 42)", BeamWalls=[0, 2],
                                FloorJoists=True,
                                JoistJoint="Dovetail (laxstjärt, Jonsson 2021)")
    parts = features.btlx_parts(ws)
    verify("hewn sill house", ws, parts)
    text = btlx.to_xml("sill", parts)
    check("hewn trapezoid sill section" in text and "dovetail ends" in text,
          "sill section and joist dovetails listed")
    features.export_btlx(ws, os.path.join(U.OUT, "knut_sill.btlx"), parts)
    App.closeDocument(doc.Name)
    log("KNUT_BTLX_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
