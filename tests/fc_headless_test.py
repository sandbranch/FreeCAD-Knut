"""Headless FreeCAD test for the Knut wall objects.

Run (FreeCADCmd exits 0 even on exceptions, so check the marker line):
  flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/fc_headless_test.py
Output goes to tests/out/fc_headless_test.txt; success ends with KNUT_HEADLESS_OK.
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)
out = open(os.path.join(OUT, "fc_headless_test.txt"), "w")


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

    # FreeCAD imports the ``freecad`` namespace before this script runs, so a
    # later sys.path entry is not picked up; extend its search path directly.
    if os.path.join(ROOT, "freecad") not in list(freecad.__path__):
        freecad.__path__.append(os.path.join(ROOT, "freecad"))
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    D, H, N = 250.0, 220.0, 12
    doc = App.newDocument("KnutHeadless")
    ws = features.make_wall_set(
        rectangle(6000, 4000), doc=doc, Diameter=D, CourseHeight=H, LogCount=N
    )
    walls = features.walls_of(ws)
    check(len(walls) == 4, f"4 walls (got {len(walls)})")

    def survey():
        total_logs, zmin, zmax, all_valid = 0, 1e18, -1e18, True
        for w in walls:
            shape = w.Shape
            solids = shape.Solids
            total_logs += len(solids)
            all_valid &= shape.isValid() and all(s.isValid() and s.Volume > 0 for s in solids)
            bb = shape.BoundBox
            zmin, zmax = min(zmin, bb.ZMin), max(zmax, bb.ZMax)
        return total_logs, zmin, zmax, all_valid

    n, zmin, zmax, ok = survey()
    check(ok, "all wall shapes and log solids valid")
    check(n == 4 * N, f"log count {n} == {4 * N}")
    expect_h = D + (N - 1) * H
    check(abs(zmin) < 1e-6, f"bottom on base plane (zmin={zmin:.3f})")
    check(abs(zmax - expect_h) < 1e-6, f"total height {zmax:.3f} == {expect_h}")
    check(abs(ws.ActualHeight.Value - expect_h) < 1e-6, "ActualHeight property")
    check([w.HalfLogStart for w in walls] == [False, True, False, True], "half-log alternation")
    shape0 = walls[0].Shape
    # Default ProjectionMode "ILBA minimum": D/2 + 230 past each corner
    check(abs(shape0.BoundBox.XLength - (6000 + 2 * (D / 2 + 230))) < 1e-6,
          f"wall 0 length with projections {shape0.BoundBox.XLength:.1f}")
    half = walls[1].Shape.Solids
    bottom = min(half, key=lambda s: s.BoundBox.ZMin)
    check(abs(bottom.BoundBox.ZMin) < 1e-6 and bottom.BoundBox.ZLength < D,
          f"half log flat at base, height {bottom.BoundBox.ZLength:.1f} < {D}")
    log("volume wall0", round(shape0.Volume))

    # Change parameters and recompute
    ws.LogCount = 8
    ws.Diameter = 300
    ws.CourseHeight = 260
    doc.recompute()
    n, zmin, zmax, ok = survey()
    expect_h = 300 + 7 * 260
    check(ok and n == 4 * 8, f"after edit: valid, {n} logs")
    check(abs(zmax - expect_h) < 1e-6, f"after edit: height {zmax:.3f} == {expect_h}")
    check(all("Invalid" not in w.State and "Touched" not in w.State for w in walls), "no wall invalid or touched")

    # Height-driven mode
    ws.HeightMode = "WallHeight"
    ws.WallHeight = 3000
    doc.recompute()
    n, zmin, zmax, ok = survey()
    check(zmax <= 3000 + 1e-6 and zmax > 3000 - 260, f"WallHeight 3000 -> top {zmax:.1f}, {n // 4} logs/wall")

    # Plan edit: L-shape (6 walls) and sync
    ws.Points = [App.Vector(*p, 0) for p in
                 [(0, 0), (6000, 0), (6000, 2500), (3500, 2500), (3500, 4000), (0, 4000)]]
    doc.recompute()
    walls = features.sync_walls(ws)
    doc.recompute()
    n, zmin, zmax, ok = survey()
    check(len(walls) == 6 and ok, f"L-shape: {len(walls)} walls valid")
    check(not [w for w in ws.Warnings if "same" in w], f"L-shape warnings: {list(ws.Warnings)}")

    # Save / reload round trip
    path = os.path.join(OUT, "knut_headless.FCStd")
    doc.saveAs(path)
    App.closeDocument(doc.Name)
    doc = App.openDocument(path)
    ws2 = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    ws2.LogCount = 5
    ws2.HeightMode = "LogCount"
    doc.recompute()
    w2 = features.walls_of(ws2)
    check(len(w2) == 6 and all(len(w.Shape.Solids) == 5 for w in w2), "reload + edit works")

    App.closeDocument(doc.Name)

    # Files saved by step 1/2 code (AutoProjection bool, CourseHeight 220)
    # open with their geometry unchanged: AutoProjection becomes ProjectionMode.
    for name, mode, length in (("step2_factor", "Factor of D", 3000 + 2 * 1.4 * 250),
                               ("step2_fixed", "Fixed", 3000 + 2 * 400)):
        doc = App.openDocument(os.path.join(ROOT, "tests", "data", name + ".FCStd"))
        ws3 = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
        check("AutoProjection" not in ws3.PropertiesList, f"{name}: AutoProjection migrated")
        check(ws3.ProjectionMode == mode, f"{name}: ProjectionMode {ws3.ProjectionMode}")
        check(abs(ws3.CourseHeight.Value - 220) < 1e-9, f"{name}: CourseHeight kept at 220")
        for o in doc.Objects:
            o.touch()
        doc.recompute()
        w3 = features.walls_of(ws3)
        got = w3[0].Shape.BoundBox.XLength
        check(abs(got - length) < 1e-6, f"{name}: log length unchanged after recompute ({got:.1f})")
        check(all(w.Shape.isValid() and len(w.Shape.Solids) == 3 for w in w3),
              f"{name}: walls valid")
        App.closeDocument(doc.Name)

    log("KNUT_HEADLESS_OK")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
out.close()
