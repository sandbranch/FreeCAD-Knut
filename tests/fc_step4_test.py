"""Headless FreeCAD test for the step 4 joints: dovetails at skewed
corners, the dovetailed blind notch at T-junctions and the enkelhaksknut's
inhak at T-junctions.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_step4_test.py
Output: tests/out/fc_step4_test.txt; success ends with KNUT_STEP4_OK.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_step4_test")
check = log.check

try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features, notches as N
    from freecad.knut.layout import rectangle

    D, H, W = 250.0, 235.0, 200.0

    def inside(pieces, k, p):
        return any(U.inside(s, p) for s in pieces[k])

    def plane_probes(name, pieces, plan, lay, corners, pts_ab):
        """Lower tail top and upper tail bottom on each PlaneHak's plane."""
        n = 0
        for k, rs in plan.removals.items():
            for h in rs:
                if not isinstance(h, N.PlaneHak) or h.corner not in corners:
                    continue
                for a, b in pts_ab(h):
                    x = h.point[0] + a * h.e_lo[0] + b * h.e_up[0]
                    y = h.point[1] + a * h.e_lo[1] + b * h.e_up[1]
                    z = h.z_at(a, b)
                    ok = (inside(pieces, k, (x, y, z - 3)) and not inside(pieces, k, (x, y, z + 3))
                          and inside(pieces, h.upper, (x, y, z + 3))
                          and not inside(pieces, h.upper, (x, y, z - 3)))
                    if not ok:
                        log(f"probe failed: lower {k} upper {h.upper} a={a:.0f} b={b:.0f} z={z:.1f}")
                    check(ok, f"{name}: lower top / upper bottom on the plane, {k} under "
                          f"{h.upper} at a={a:.0f} b={b:.0f}")
                    n += 1
        return n

    # --- Skewed dovetail corners (63.4 / 116.6 degree parallelogram) --------
    doc = App.newDocument("SkewDove")
    pts = [(0, 0), (4000, 0), (5000, 2000), (1000, 2000)]
    ws = features.make_wall_set(pts, doc=doc, LogCount=5, Profile="Square / hewn",
                                NotchType="Dovetail (full)", DovetailSlope=10)
    pieces, plan, lay = U.house_check(log, "skewed full dovetail", ws)
    check(any("skewed dovetail" in w for w in ws.Warnings), "skew: square-end warning")
    check(sum(isinstance(r, N.PlaneHak) for r in plan.all_removals) > 0,
          "skew: dovetail planes built")

    def ab_skew(h):
        s = abs(h.e_lo[0] * h.e_up[1] - h.e_lo[1] * h.e_up[0])
        wa, wb = h.a1 if h.a1 < 0.9 * W / s else W / 2 / s, W / 2 / s
        return [(0.5 * wa, 0.5 * wb), (-0.5 * wa, 0.6 * wb), (0.4 * wa, -0.6 * wb)]

    n = plane_probes("skew", pieces, plan, lay, {1, 2}, ab_skew)
    log("skew plane probes", n)
    ws.NotchType = "Half dovetail"
    doc.recompute()
    pieces, plan, lay = U.house_check(log, "skewed half dovetail", ws)
    plane_probes("skew half", pieces, plan, lay, {0, 3}, ab_skew)
    App.closeDocument(doc.Name)

    # --- Dovetailed blind notch at T-junctions ------------------------------
    doc = App.newDocument("BlindDove")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=6,
                                Profile="Square / hewn", NotchType="Dovetail (full)",
                                TeeJoint="Blind", interior=[((3000, 0), (3000, 4000))])
    pieces, plan, lay = U.house_check(log, "blind dovetail tees", ws)
    check(not any("pass through" in w or "corners only" in w for w in ws.Warnings),
          "blind tee: dovetail built, no fallback warning")
    tees = {c.index for c in lay.corners if c.kind == "tee"}

    def ab_tee(h):
        if h.tb > 0:  # interior over host: a across the interior log, b to its end at 0
            return [(0.5 * h.a1, -50.0), (-0.5 * h.a1, -20.0), (0.0, -90.0)]
        return [(-50.0, 40.0), (-20.0, -60.0), (-90.0, 0.0)]  # host over interior, flat

    n = plane_probes("blind tee", pieces, plan, lay, tees, ab_tee)
    log("blind tee plane probes", n)
    inner = [s for k, v in pieces.items() if k[0] == 4 for s in v]
    check(all(s.BoundBox.YMin > -1e-6 and s.BoundBox.YMax < 4000 + 1e-6 for s in inner),
          "interior logs stop at the host axes (blind)")
    # No hidden pocket: the host keeps its wood on the outer half at the tee.
    hosts = [lg for lg in lay.walls[0].logs if lg.course >= 1]
    ok = all(inside(pieces, (0, lg.course), (3000, -W / 4, lg.z)) for lg in hosts)
    check(ok, "host logs whole on their outer half at the tee (no pocket)")
    # Tail widens towards its end: interior over host is lower at the end.
    h = [r for r in plan.all_removals if isinstance(r, N.PlaneHak) and r.corner in tees
         and r.tb > 0][0]
    check(h.z_at(0, 0) < h.z_at(0, -W / 2), "interior's underside falls towards its end")
    ws.NotchGap = 6
    doc.recompute()
    U.house_check(log, "blind dovetail tees, notch gap 6", ws, check_contact=False)
    App.closeDocument(doc.Name)

    # --- Enkelhaksknut inhak at T-junctions ----------------------------------
    doc = App.newDocument("EnkelTee")
    ws = features.make_wall_set(rectangle(6000, 4000), doc=doc, LogCount=5,
                                NotchType="Enkelhaksknut (tröskel + inhak)",
                                interior=[((3000, 0), (3000, 4000))])
    pieces, plan, lay = U.house_check(log, "enkelhaksknut with tees", ws)
    tees = {c.index for c in lay.corners if c.kind == "tee"}
    by = {N.key(lg): lg for lg in lay.all_logs}
    inh = []
    for k, rs in plan.removals.items():
        haks = [r for r in rs if isinstance(r, N.TopHak) and r.corner in tees]
        floors = sorted({round(r.z_m, 6) for r in haks})
        inh += [(k, r) for r in haks if len(floors) > 1 and round(r.z_m, 6) == floors[0]]
    check(len(inh) > 0, f"inhak cut at T-junctions ({len(inh)})")
    for k, r in inh[:4]:
        up = by[r.upper]
        um = 0.5 * (r.u0 + r.u1)
        dx, dy = up.end[0] - up.start[0], up.end[1] - up.start[1]
        L = (dx * dx + dy * dy) ** 0.5
        x, y = up.start[0] + dx / L * um, up.start[1] + dy / L * um
        z = r.z_m + 0.4 * (H / 8)
        check(not inside(pieces, k, (x, y, z)) and inside(pieces, r.upper, (x, y, z)),
              f"tee inhak: lower {k} hollow, upper {r.upper} tooth fills it")
    App.closeDocument(doc.Name)

    log("KNUT_STEP4_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
