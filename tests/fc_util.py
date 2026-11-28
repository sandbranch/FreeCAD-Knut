"""Shared helpers for the FreeCAD-side tests (import after FreeCAD is up)."""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "tests", "out")
TOL_VOLUME = 1.0


def setup_path():
    sys.path.insert(0, ROOT)
    import freecad

    if os.path.join(ROOT, "freecad") not in list(freecad.__path__):
        freecad.__path__.append(os.path.join(ROOT, "freecad"))


class Log:
    """Writes PASS/FAIL lines to tests/out/<name>.txt."""

    def __init__(self, name):
        os.makedirs(OUT, exist_ok=True)
        self.f = open(os.path.join(OUT, name + ".txt"), "w")

    def __call__(self, *a):
        self.f.write(" ".join(str(x) for x in a) + "\n")
        self.f.flush()

    def check(self, cond, msg):
        self(("PASS " if cond else "FAIL ") + msg)
        if not cond:
            raise AssertionError(msg)


def all_solids(walls):
    """[(label, solid)] over every solid of every wall."""
    return [((w.WallIndex, i), s) for w in walls for i, s in enumerate(w.Shape.Solids)]


def solids(walls):
    return dict(all_solids(walls))


def interference(walls):
    logs = all_solids(walls)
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


def validity(walls, single=True):
    ok = True
    for w in walls:
        ok &= w.Shape.isValid()
        for s in w.Shape.Solids:
            ok &= s.isValid() and s.Volume > 0 and len(s.Shells) == 1
    return ok


def contact(ws, walls):
    from freecad.knut import features

    by = solids(walls)
    gaps = [by[c.upper].distToShape(by[c.lower])[0]
            for c in features.notch_plan_for(ws).all_cuts]
    return (max(gaps) if gaps else 0.0), len(gaps)


def full_check(log, name, ws, check_contact=True):
    import time
    from freecad.knut import features

    walls = features.walls_of(ws)
    log.check(validity(walls), f"{name}: all logs valid single-shell solids")
    t0 = time.time()
    total, worst, tested = interference(walls)
    log(f"{name}: interference {total:.4f} mm3, worst {worst}, {tested} pairs tested "
        f"({time.time() - t0:.1f}s)")
    log.check(total < TOL_VOLUME, f"{name}: zero interference")
    if check_contact:
        g, n = contact(ws, walls)
        log(f"{name}: contact over {n} cut pairs, max gap {g:.2e} mm")
        log.check(g < 1e-6, f"{name}: every cut pair in contact")
    log(f"{name}: warnings {list(ws.Warnings)}")
    return walls


def inside(s, p):
    import FreeCAD as App

    return s.isInside(App.Vector(*p), 1e-6, True)
