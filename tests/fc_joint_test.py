"""Headless FreeCAD test for the joint options added after step 2:
K3-Cottage hUp on the saddle notch (NotchTopDepth) and the Nordic knut.

Run (FreeCADCmd exits 0 even on exceptions, so check the marker line):
  flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_joint_test.py
Output: tests/out/fc_joint_test.txt; success ends with KNUT_JOINT_OK.

For each case: every log one valid solid, zero common volume between every
pair of logs whose bounding boxes overlap, every cut pair in contact (no gap),
point probes of the expected shape, recompute after edits.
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
out = open(os.path.join(OUT, "fc_joint_test.txt"), "w")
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
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    def solids(walls):
        return {(w.WallIndex, i): s for w in walls for i, s in enumerate(w.Shape.Solids)}

    def interference(walls):
        logs = list(solids(walls).items())
        total, worst, tested = 0.0, (0.0, None), 0
        for i in range(len(logs)):
            for j in range(i + 1, len(logs)):
                a, b = logs[i][1], logs[j][1]
                if not a.BoundBox.intersect(b.BoundBox):
                    continue
                tested += 1
                v = a.common(b).Volume
                total += v
                if v > worst[0]:
                    worst = (v, (logs[i][0], logs[j][0]))
        return total, worst, tested

    def validity(walls):
        ok = True
        for w in walls:
            ok &= w.Shape.isValid()
            for s in w.Shape.Solids:
                ok &= s.isValid() and s.Volume > 0 and len(s.Shells) == 1
        return ok

    def contact(ws, walls):
        by = solids(walls)
        gaps = [by[c.upper].distToShape(by[c.lower])[0]
                for c in features.notch_plan_for(ws).all_cuts]
        return max(gaps), len(gaps)

    def full_check(name, ws):
        walls = features.walls_of(ws)
        check(validity(walls), f"{name}: all logs valid single solids")
        t0 = time.time()
        total, worst, tested = interference(walls)
        log(f"{name}: interference {total:.4f} mm3, worst {worst}, {tested} pairs tested "
            f"({time.time() - t0:.1f}s)")
        check(total < TOL_VOLUME, f"{name}: zero interference")
        g, n = contact(ws, walls)
        log(f"{name}: contact over {n} cut pairs, max gap {g:.2e} mm")
        check(g < 1e-6, f"{name}: every cut pair in contact")
        log(f"{name}: warnings {list(ws.Warnings)}")
        return walls

    def inside(s, p):
        return s.isInside(App.Vector(*p), 1e-6, True)

    D, H = 250.0, 235.0

    # --- Saddle with hUp ---------------------------------------------------
    doc = App.newDocument("KnutHup")
    HUP = 40.0
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                NotchTopDepth=HUP)
    log(f"time build hUp house {time.time() - t0:.2f}s")
    walls = full_check("hUp 40", ws)
    by = solids(walls)
    # Wall 1 log 1 (half-start wall, axis z = D/2 + H/2) lies under wall 0
    # log 1 (axis D/2 + H) at corner 1 (x=4000, y=0): its top is cut down by hUp.
    lo = by[(1, 1)]
    ztop = D / 2 + H / 2 + D / 2
    check(not inside(lo, (4000, 0, ztop - HUP + 3)), "hUp: lower log cut on top at corner")
    check(inside(lo, (4000, 0, ztop - HUP - 3)), "hUp: wood below the hUp floor")
    check(inside(lo, (4000, 1500, ztop - 3)), "hUp: lower log top round away from corner")
    up = by[(0, 1)]
    zup = D / 2 + H - D / 2  # raw bottom of the upper log
    floor = ztop - HUP
    check(not inside(up, (4000, 0, floor - 3)), "hUp: upper cup still hollow below the floor")
    check(inside(up, (4000, 0, floor + 3)), "hUp: upper cup only reaches the hUp floor")
    check(any("ILBA 3.A" in w for w in ws.Warnings), "hUp: self-draining warning")
    ws.NotchTopDepth = 500
    doc.recompute()
    check(any("clamped" in w for w in ws.Warnings), "hUp beyond the overlap is clamped")
    full_check("hUp clamped to overlap", ws)
    App.closeDocument(doc.Name)

    # --- Nordic knut -------------------------------------------------------
    doc = App.newDocument("KnutNordic")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                NotchType="Nordic knut (rundknut)")
    log(f"time build Nordic house {time.time() - t0:.2f}s")
    walls = full_check("Nordic", ws)
    by = solids(walls)
    m = 0.64 * D
    z = D / 2 + H  # wall 0 log 1
    a = by[(0, 1)]
    check(not inside(a, (4000, (m / 2 + D / 2) / 2, z)), "Nordic: neck narrower than the log at mid height")
    check(inside(a, (4000, m / 2 - 3, z)), "Nordic: neck keeps wood inside the hexagon")
    check(inside(a, (2000, (m / 2 + D / 2) / 2, z)), "Nordic: log round away from the corner")
    zm_up = z + H / 4  # meeting level with wall 1 log 2 above
    zm_lo = z - H / 4  # meeting level with wall 1 log 1 below
    check(not inside(a, (4000, 0, zm_up + 3)), "Nordic: upper hak (top of the log) cut to mid height")
    check(inside(a, (4000, 0, zm_up - 3)), "Nordic: wood below the upper hak floor")
    check(not inside(a, (4000, 0, zm_lo - 3)), "Nordic: lower hak (underside) cut to mid height")
    check(inside(a, (4000, 0, zm_lo + 3)), "Nordic: wood above the lower hak roof")
    b = by[(1, 2)]  # crossing log above, axis z + H/2
    check(not inside(b, (4000, 0, zm_up - 3)), "Nordic: crossing log hollow below the meeting level")
    check(inside(b, (4000, 0, zm_up + 3)), "Nordic: crossing log wood above it")
    check(abs(a.BoundBox.ZMax - (z + D / 2)) < 1e-6, "Nordic: log top still round between corners")
    t0 = time.time()
    ws.NeckWidthFactor = 0.75
    ws.LogCount = 4
    doc.recompute()
    log(f"time recompute Nordic edit {time.time() - t0:.2f}s")
    full_check("Nordic neck 0.75", ws)
    App.closeDocument(doc.Name)

    doc = App.newDocument("KnutNordicSkew")
    A, B = 4000.0, 3000.0
    pts = [(0, 0), (A, 0), (A + B * 0.5, B * math.sqrt(3) / 2), (B * 0.5, B * math.sqrt(3) / 2)]
    ws = features.make_wall_set(pts, doc=doc, LogCount=4, NotchType="Nordic knut (rundknut)")
    full_check("Nordic 60/120", ws)
    App.closeDocument(doc.Name)

    # --- Notch gap ------------------------------------------------------------
    def gap_check(name, ws):
        walls = features.walls_of(ws)
        check(validity(walls), f"{name}: all logs valid single solids")
        total, worst, tested = interference(walls)
        log(f"{name}: interference {total:.4f} mm3 over {tested} pairs")
        check(total < TOL_VOLUME, f"{name}: zero interference")
        log(f"{name}: warnings {list(ws.Warnings)}")
        return solids(walls)

    G = 10.0
    doc = App.newDocument("KnutGap")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=4,
                                NotchType="Nordic knut (rundknut)", NotchGap=G)
    by = gap_check("Nordic gap 10", ws)
    z = D / 2 + H
    zm = z + H / 4
    a, b = by[(0, 1)], by[(1, 2)]
    check(not inside(a, (4000, 0, zm - G / 2 + 2)) and not inside(b, (4000, 0, zm + G / 2 - 2)),
          "Nordic gap: open space at the meeting level")
    check(inside(a, (4000, 0, zm - G / 2 - 2)) and inside(b, (4000, 0, zm + G / 2 + 2)),
          "Nordic gap: wood just outside it, gap is 10 mm")
    ws.NotchType = "Saddle (round notch)"
    doc.recompute()
    by = gap_check("saddle crown gap 10", ws)
    lo_top = D / 2 + H / 2 + D / 2  # wall 1 log 1 top, under wall 0 log 1
    up = by[(0, 1)]
    check(not inside(up, (4000, 0, lo_top + G - 2)), "saddle gap: cup crown open by 10 mm")
    check(inside(up, (4000, 0, lo_top + G + 2)), "saddle gap: wood above the crown gap")
    g = by[(0, 1)].distToShape(by[(1, 1)])[0]
    check(g < 1e-6, f"saddle gap: cup still bears on its flanks (distance {g:.2e})")
    ws.NotchTopDepth = 40
    doc.recompute()
    gap_check("saddle hUp 40 gap 10", ws)
    App.closeDocument(doc.Name)

    # --- Enkelhaksknut (troskel + inhak) ----------------------------------------
    doc = App.newDocument("KnutEnkelhak")
    t0 = time.time()
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=5,
                                NotchType="Enkelhaksknut (tröskel + inhak)")
    log(f"time build enkelhak house {time.time() - t0:.2f}s")
    walls = full_check("enkelhak", ws)
    by = solids(walls)
    lo, up = by[(1, 1)], by[(0, 1)]
    zm = D / 2 + 0.75 * H
    dI = H / 8
    q = 0.64 * D / 4  # B/4 from the knut centre
    zi = zm - dI / 2
    check(not inside(lo, (4000 - q - 20, 0, zi)) and inside(up, (4000 - q - 20, 0, zi)),
          "enkelhak: inhak in the lower log on the inner side, filled by the upper's tooth")
    check(inside(lo, (4000 - q + 20, 0, zi)) and not inside(up, (4000 - q + 20, 0, zi)),
          "enkelhak: troskel (threshold) of the lower log towards the outer side")
    check(inside(lo, (4000 - q - 20, 0, zm - dI - 3)), "enkelhak: wood under the inhak floor")
    check(not inside(lo, (4000, 0, zm + 3)) and inside(lo, (4000, 0, zm - 3)),
          "enkelhak: overhak floor (troskel top) at the meeting level")
    ws.NotchGap = 10
    doc.recompute()
    walls = features.walls_of(ws)
    check(validity(walls), "enkelhak gap 10: valid")
    total, worst, tested = interference(walls)
    log(f"enkelhak gap 10: interference {total:.4f} mm3 over {tested} pairs")
    check(total < TOL_VOLUME, "enkelhak gap 10: zero interference")
    by = solids(walls)
    lo, up = by[(1, 1)], by[(0, 1)]
    check(not inside(lo, (4000 - q, 0, zi)) and not inside(up, (4000 - q, 0, zi)),
          "enkelhak gap: 10 mm open between troskel edge and tooth (Bjork B/4 -+ 5)")
    check(inside(lo, (4000 - q + 8, 0, zi)) and inside(up, (4000 - q - 8, 0, zi)),
          "enkelhak gap: wood just outside it")
    ws.NotchGap = 0
    ws.Profile = "Round on two sides"
    doc.recompute()
    full_check("enkelhak on round-on-two-sides", ws)
    path = os.path.join(OUT, "joint_enkelhak.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    check(ws.NotchType.startswith("Enkelhaksknut"), "enkelhak kept over save/reopen")
    ws.InhakDepth = 20
    doc.recompute()
    full_check("enkelhak reopened, inhak 20", ws)
    App.closeDocument(doc.Name)

    log("KNUT_JOINT_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
out.close()
