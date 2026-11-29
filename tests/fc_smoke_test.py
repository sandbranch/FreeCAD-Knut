"""Fast FreeCAD smoke test for every push (the full suites run nightly).

One small round house with saddle notches, one small gable house with
purlins: build, validity, pairwise interference, contact, a few probes,
an edit + recompute and save/reopen. A couple of minutes on a CI runner.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_smoke_test.py
Output: tests/out/fc_smoke_test.txt; success ends with KNUT_SMOKE_OK.
"""
import os
import sys
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_smoke_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    D, H = 250.0, 235.0
    t_all = time.time()

    # One notch type: the default saddle (round notch) with the long groove.
    doc = App.newDocument("SmokeSaddle")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=4)
    log(f"time build saddle house {time.time() - t0:.2f}s")
    check(list(ws.Warnings) == [], "default saddle house has no warnings")
    pieces, plan, lay = U.house_check(log, "saddle 4 x 3 m", ws)
    every = [s for v in pieces.values() for s in v]
    # Corner (0, 0): the upper log's cup is hollow where the lower log is.
    w0, w3 = lay.walls[0], lay.walls[3]
    up, lo = (w0, w3) if w0.logs[1].z > w3.logs[1].z else (w3, w0)
    check(len(pieces[(up.index, 1)]) == 1, "upper corner log one solid")
    lo_log = [lg for lg in lo.logs if lg.z < up.logs[1].z][-1]
    check(not U.inside(pieces[(up.index, 1)][0], (0, 0, lo_log.z)),
          "upper log hollow at the crossing log's axis (cup)")
    check(any(U.inside(s, (0, 0, lo_log.z)) for s in every), "crossing log fills the cup")
    ws.LogCount = 5
    doc.recompute()
    U.house_check(log, "edited to 5 logs", ws)
    path = os.path.join(U.OUT, "smoke_saddle.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.LogCount == 5 and ws.NotchType == "Saddle (round notch)",
          "settings kept over save/reopen")
    doc.recompute()
    check(all(w.Shape.isValid() and w.Shape.Solids for w in features.walls_of(ws)),
          "reopened walls recompute valid")
    App.closeDocument(doc.Name)

    # Roof basic: gables on the short walls, purlins.
    doc = App.newDocument("SmokeRoof")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=4,
                                GableWalls=[1, 3])
    log(f"time build gable house {time.time() - t0:.2f}s")
    pieces, plan, lay = U.house_check(log, "gables 4 x 3 m", ws)
    roof = features.roof_of(ws)
    check(roof is not None and roof.NumberOfPurlins == len(lay.roof.purlins) > 0,
          f"roof object with {roof.NumberOfPurlins if roof else 0} purlins")
    check(all(len(pieces[(-1, pu.course)]) == 1 for pu in lay.roof.purlins),
          "every purlin one solid")
    check(any(lg.gable for lg in lay.logs), "gable courses above the eaves")
    App.closeDocument(doc.Name)

    # The Knut house quick start, small: builds, valid, the plan's solid count.
    doc = App.newDocument("SmokeHouse")
    t0 = time.time()
    ws = features.make_knut_house(3600, 3000, log_count=8, doc=doc)
    log(f"time build Knut house {time.time() - t0:.2f}s")
    check(all("KNL-002" in w for w in ws.Warnings), f"Knut house warnings {list(ws.Warnings)}")
    pieces, plan, lay = U.log_pieces(ws)
    objs = features.walls_of(ws) + [features.roof_of(ws), features.members_of(ws)]
    n_obj = sum(len(o.Shape.Solids) for o in objs)
    n_plan = sum(len(v) for v in pieces.values()) + len(lay.members) + len(lay.roof.deck)
    check(n_obj == n_plan and all(o.Shape.isValid() for o in objs),
          f"Knut house: {n_obj} valid solids, as planned")
    check(len(ws.Openings) == 3 and features.bucks_of(ws) is not None,
          "door, two windows, bucks")
    App.closeDocument(doc.Name)

    log(f"time total {time.time() - t_all:.1f}s")
    log("KNUT_SMOKE_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
