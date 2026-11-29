"""Headless FreeCAD test: the Knut house quick start (make_knut_house), as
a demo and an end-to-end check: every part together (Nordic knut, hewn
sill, door and windows with slots, bucks and settling space, gables with
seam purlins and reistro, dovetailed floor joists, corner stones), then its
log list and BTLx export.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_house_test.py
Output: tests/out/fc_house_test.txt; success ends with KNUT_HOUSE_OK.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_house_test")
check = log.check

try:
    import FreeCAD as App
    import Part

    U.setup_path()
    from freecad.knut import btlx, features, notches

    doc = App.newDocument("House")
    t0 = time.time()
    ws = features.make_knut_house(doc=doc)
    log(f"time build {time.time() - t0:.2f}s")
    # The one warning every Nordic house with ILBA's groove rule gets (KNL-002
    # wants a wider groove than ILBA allows; see Step 2c).
    check(all("KNL-002" in w for w in ws.Warnings) and len(ws.Warnings) == 1,
          f"default Knut house: only the KNL-002 groove note {list(ws.Warnings)}")
    ops = list(ws.Openings)
    check([o.Kind for o in ops] == ["Door", "Window", "Window"], "a door and two windows")
    pieces, plan, lay = U.house_check(log, "Knut house", ws)
    check(len(features.walls_of(ws)) == 4 and features.roof_of(ws) is not None and
          features.members_of(ws) is not None and features.bucks_of(ws) is not None,
          "walls, roof, members and bucks objects")
    check(all(lg.sill for w in lay.walls for lg in w.logs[:1]), "every wall starts on a sill")
    check(lay.roof.purlins and any(lg.gable for lg in lay.logs), "gables and purlins")
    check(any(m.kind == "joist" for m in lay.members) and
          any(m.kind == "foundation" for m in lay.members), "joists and corner stones")
    # The door stands on the threshold log (course 1, the second log): the
    # opening starts at the underside of the log above it.
    res = features.openings_for(ws, lay)
    check([o.Anchor for o in ops] == ["Start corner", "End corner", "Wall centre"] and
          all(o.SillCourse >= 0 and o.HeadCourse > o.SillCourse and o.AutoSettling
              for o in ops), "openings tied to corners/centre and to courses")
    door = res[0]
    thr = lay.walls[0].logs[features.THRESHOLD_COURSE]
    nxt = lay.walls[0].logs[features.THRESHOLD_COURSE + 1]
    z0 = lay.params.base + door.sill
    check(abs(z0 - nxt.bottom) < 1e-6, f"door bottom {z0:.1f} on the log edge {nxt.bottom:.1f}")
    x = door.offset + door.width / 2
    check(not any(U.inside(s, (x, 0, nxt.z)) for s in pieces[(0, nxt.course)]),
          "the log above the threshold is cut away inside the door")
    check(any(U.inside(s, (x, 0, thr.z)) for s in pieces[(0, thr.course)]),
          "the threshold log runs on under the door")
    js = [m for m in lay.members if m.kind == "joist"]
    check(max(m.z_range[1] for m in js) < z0, "the threshold stands above the floor joists")
    for o in res:
        need = float(ws.SettlingAllowance) / 100 * o.height
        check(o.settling >= need - 0.5 and o.buck > 0 and o.slot_width > 0,
              f"{o.name}: settling {o.settling:.0f} mm, bucks and jamb slots")

    def on_edges(lay, label):
        """Every opening's sill and head on log edges of its wall, the end
        window 1200 from the end corner, the gable window centred."""
        res = features.openings_for(ws, lay)
        for o, src in zip(res, ws.Openings):
            logs = [lg for lg in lay.walls[o.wall].logs if not lg.gable]
            zb = lay.params.base + o.sill
            zt = zb + o.cut_height
            check(abs(zb - logs[src.SillCourse].bottom) < 1e-6 and
                  abs(zt - logs[src.HeadCourse].top) < 1e-6,
                  f"{label}: {o.name} from {zb:.1f} to {zt:.1f} on log edges")
        L0 = lay.walls[0].axis_length
        L1 = lay.walls[1].axis_length
        check(abs(res[1].offset - (L0 - 1200 - 1000)) < 1e-6 and
              abs(res[2].offset - (L1 - 1000) / 2) < 1e-6,
              f"{label}: window 1200 from the end corner ({res[1].offset:.0f}), gable "
              f"window centred ({res[2].offset:.0f})")
        return res

    on_edges(lay, "default")
    # Bucks clear of every log and member.
    bk = features.bucks_of(ws).Shape.Solids
    every = Part.makeCompound([s for v in pieces.values() for s in v])
    common = sum(b.common(every).Volume for b in bk)
    check(len(bk) == 6 and common < 1.0, f"6 bucks, {common:.4f} mm3 in the logs")
    # Log list and BTLx.
    rows = features.log_list(ws)
    kinds = {r.kind for r in rows}
    check({"sill", "half sill", "log", "gable log", "purlin", "joist", "board",
           "buck"} <= kinds, f"log list kinds {sorted(kinds)}")
    parts = features.btlx_parts(ws)
    path = os.path.join(U.OUT, "knut_house.btlx")
    features.export_btlx(ws, path, parts)
    log("BTLx", btlx.summary(parts))
    check(btlx.summary(parts).get("JackRafterCut", 0) > 0, "BTLx written with roof cuts")
    # Edit: a longer and wider house, more logs and a taller course:
    # the openings follow (anchors and courses), nothing to warn about.
    ws.LogCount = 13
    ws.CourseHeight = 240
    ws.Points = [App.Vector(x, y, 0) for x, y in ((0, 0), (5800, 0), (5800, 4400), (0, 4400))]
    doc.recompute()
    check(all("KNL-002" in w for w in ws.Warnings),
          f"edited house: only the KNL-002 note {list(ws.Warnings)}")
    pieces, plan, lay = U.house_check(log, "13 logs, H 240, 5.8 x 4.4 m", ws)
    on_edges(lay, "edited")
    path = os.path.join(U.OUT, "knut_house.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    doc.recompute()
    check(ws.LogCount == 13 and len(ws.Openings) == 3 and
          ws.Openings[1].Anchor == "End corner" and ws.Openings[0].HeadCourse > 0,
          "reopened house keeps its settings")
    # Too few logs for the openings' head courses: clamped and reported.
    ws.LogCount = 7
    doc.recompute()
    check(any("no longer exists" in w for w in ws.Warnings) and
          any("no whole log is left above" in w for w in ws.Warnings),
          "7 logs: missing head courses reported")
    check(all(w.isValid() for w in features.walls_of(ws)) and
          all(not w.Shape.isNull() for w in features.walls_of(ws)), "7 logs: walls still build")
    App.closeDocument(doc.Name)
    # A smaller house from the parameters.
    doc = App.newDocument("Small")
    ws = features.make_knut_house(3600, 3000, log_count=11, diameter=220,
                                  course_height=207, pitch=30, doc=doc)
    log("small house warnings", list(ws.Warnings))
    check(all("KNL-002" in w for w in ws.Warnings), "small house: only the KNL-002 note")
    check([o.WallIndex for o in ws.Openings] == [0, 2, 1],
          "no room beside the door: the window moves to the back wall")
    pieces, plan, lay = U.house_check(log, "small house 3.6 x 3.0, D 220", ws)
    App.closeDocument(doc.Name)
    log("KNUT_HOUSE_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
