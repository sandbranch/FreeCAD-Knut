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


def log_pieces(ws):
    """({log key: [solids]}, plan, layout) for every log of a wall set,
    purlins included, rebuilt with the same (cached) code the objects use."""
    from freecad.knut import features, geometry, notches

    lay = features.layout_for(ws)
    plan = features.notch_plan_for(ws, lay)
    by = {notches.key(lg): lg for lg in lay.all_logs}
    pieces = {k: geometry.notched_log_solid(lg, plan, by).Solids for k, lg in by.items()}
    return pieces, plan, lay


def house_check(log, name, ws, check_contact=True):
    """Validity, pairwise interference and contact over every log piece and
    purlin, keyed by log (works when logs split into pieces or vanish)."""
    import time
    import Part
    from freecad.knut import features

    from freecad.knut import geometry, notches

    objs = features.walls_of(ws)
    r = features.roof_of(ws)
    if r is not None:
        objs.append(r)
    mo = features.members_of(ws)
    if mo is not None:
        objs.append(mo)
    pieces, plan, lay = log_pieces(ws)
    # Members (joists, ceiling beams, foundation, rafters, boards) by key.
    mlist = list(lay.members) + (list(lay.roof.deck) if lay.roof is not None else [])
    mkeys = {}
    for i, m in enumerate(mlist):
        k = ("m", i)
        pieces[k] = [geometry.member_solid(m)]
        mkeys[id(m)] = k
    n_obj = sum(len(o.Shape.Solids) for o in objs)
    n_key = sum(len(v) for v in pieces.values())
    log.check(n_obj == n_key, f"{name}: objects hold {n_obj} solids, the plan {n_key}")
    ok = all(o.Shape.isValid() for o in objs)
    ok &= all(s.isValid() and s.Volume > 0 and len(s.Shells) == 1
              for v in pieces.values() for s in v)
    log.check(ok, f"{name}: every log piece and purlin a valid single-shell solid")
    flat = [(k, s) for k, v in pieces.items() for s in v]
    t0 = time.time()
    total, worst, tested = 0.0, (0.0, None), 0
    for i in range(len(flat)):
        for j in range(i + 1, len(flat)):
            a, b = flat[i][1], flat[j][1]
            if not a.BoundBox.intersect(b.BoundBox):
                continue
            tested += 1
            v = a.common(b).Volume
            total += v
            if v > worst[0]:
                worst = (v, (flat[i][0], flat[j][0]))
    log(f"{name}: interference {total:.4f} mm3, worst {worst}, {tested} pairs tested "
        f"({time.time() - t0:.1f}s)")
    log.check(total < TOL_VOLUME, f"{name}: zero interference")
    if check_contact:
        gaps = []
        for c in plan.all_cuts:
            up, lo = pieces.get(c.upper), pieces.get(c.lower)
            if up and lo:
                gaps.append((Part.makeCompound(up).distToShape(Part.makeCompound(lo))[0], c))
        g = max(gaps, key=lambda t: t[0]) if gaps else (0.0, None)
        log(f"{name}: contact over {len(gaps)} cut pairs, max gap {g[0]:.2e} mm "
            f"({g[1].kind if g[1] else ''} {g[1].upper if g[1] else ''})")
        log.check(g[0] < 1e-6, f"{name}: every cut pair in contact")
        mg = []
        for k, rs in plan.removals.items():
            for rm in rs:
                if isinstance(rm, notches.MemberCut) and pieces.get(k):
                    mk = mkeys[id(rm.member)]
                    mg.append((Part.makeCompound(pieces[k]).distToShape(
                        pieces[mk][0])[0], k, mk))
        if mg:
            w = max(mg)
            log(f"{name}: member contact over {len(mg)} log/member pairs, max gap "
                f"{w[0]:.2e} mm ({w[1]} {w[2]})")
            log.check(w[0] < 1e-6, f"{name}: every member touches the logs it passes")
    log(f"{name}: warnings {list(ws.Warnings)}")
    return pieces, plan, lay
