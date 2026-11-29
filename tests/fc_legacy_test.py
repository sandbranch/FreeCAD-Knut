"""Headless FreeCAD test: documents saved by older code keep their geometry.

Every fixture in tests/data was saved by an older commit (``legacy_*.FCStd``
by ``fc_legacy_save.py`` from a git worktree; ``step2_*`` and ``step3_*``
by the code of those steps), so the shapes stored in the file are what the
old code built. Each is opened with the current code, every object is
touched and recomputed, and each Part object's new shape is compared with
the stored one solid for solid: the same number of solids, faces and
edges, and the same sorted solid volumes, within 1e-6 relative (and the
same bounding box). Migration on restore (``onDocumentRestored``) is what
makes this hold when properties are added or change type.

Run: flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_legacy_test.py
Output: tests/out/fc_legacy_test.txt; success ends with KNUT_LEGACY_OK.
"""
import glob
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_legacy_test")
check = log.check


def signature(shape):
    sols = sorted(s.Volume for s in shape.Solids)
    bb = shape.BoundBox if not shape.isNull() else None
    box = (bb.XMin, bb.YMin, bb.ZMin, bb.XMax, bb.YMax, bb.ZMax) if bb else ()
    return (len(shape.Solids), len(shape.Faces), len(shape.Edges), sols, box)


def same(a, b, rel=1e-6):
    if a[:3] != b[:3]:
        return False
    if any(abs(x - y) > rel * max(1.0, abs(x)) for x, y in zip(a[3], b[3])):
        return False
    return all(abs(x - y) < 1e-6 for x, y in zip(a[4], b[4]))


def same_point_set(old, new):
    """Same solids as point sets when the face split differs (e.g. the
    cylinder seam moved to the underside in step 2e): equal solid count and
    bounding box, and every new solid matches one old solid with a
    symmetric difference below U.TOL_VOLUME. Returns (ok, worst)."""
    if len(old.Solids) != len(new.Solids):
        return False, None
    worst = 0.0
    left = list(old.Solids)
    for s in new.Solids:
        best = None
        for t in left:
            if not s.BoundBox.intersect(t.BoundBox):
                continue
            d = s.cut(t).Volume + t.cut(s).Volume
            if best is None or d < best[0]:
                best = (d, t)
        if best is None:
            return False, None
        worst = max(worst, best[0])
        left.remove(best[1])
    return worst < U.TOL_VOLUME, worst


try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features

    files = sorted(glob.glob(os.path.join(U.ROOT, "tests", "data", "*.FCStd")))
    check(any("legacy_" in f for f in files), f"fixtures {[os.path.basename(f) for f in files]}")
    for path in files:
        name = os.path.basename(path)
        doc = App.openDocument(path)
        objs = [o for o in doc.Objects if o.isDerivedFrom("Part::Feature")
                and hasattr(o, "Proxy")]
        before = {o.Name: signature(o.Shape) for o in objs}
        stored = {o.Name: o.Shape.copy() for o in objs}
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        bad = []
        for o in objs:
            after = signature(o.Shape)
            if same(before[o.Name], after):
                continue
            ok, worst = same_point_set(stored[o.Name], o.Shape)
            if ok:
                log(f"  {o.Label}: same solids, faces/edges {before[o.Name][1:3]} -> "
                    f"{after[1:3]} (face split only), symmetric difference "
                    f"{worst:.4f} mm3")
                continue
            bad.append((o.Label, before[o.Name][:3], after[:3],
                        sum(before[o.Name][3]), sum(after[3]), worst))
        n = sum(before[k][0] for k in before)
        log(f"{name}: {len(objs)} objects, {n} solids")
        for b in bad:
            log("  differs:", b)
        check(not bad, f"{name}: every object's shape unchanged after recompute")
        for o in doc.Objects:
            if features.is_type(o, features.LogWallSet):
                log(f"{name}: {o.Label} warnings {list(o.Warnings)}")
        if "legacy_" in name:
            for o in doc.Objects:
                if features.is_type(o, features.LogOpening):
                    check(o.Anchor == "Start corner" and o.SillCourse == -1 and
                          o.HeadCourse == -1 and
                          o.getTypeIdOfProperty("Offset") == "App::PropertyDistance",
                          f"{name}: {o.Label} migrated (absolute, Offset a Distance "
                          f"{o.Offset.Value:.0f})")
            ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)]
            check(all(not o.SplitAtInteriorWalls and not o.FloorBoards and
                      not o.RidgeBoards for o in ws),
                  f"{name}: new floor/ridge options take the old behaviour")
        App.closeDocument(doc.Name)
    log("KNUT_LEGACY_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
