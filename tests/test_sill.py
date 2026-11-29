"""Sill course (syll): thicker or hewn sills, half sills, dovetailed joists
(no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import cutlist as C  # noqa: E402
from freecad.knut import members as M  # noqa: E402
from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import (  # noqa: E402
    LogParams,
    Section,
    compute_layout,
    rectangle,
    sill_section,
)

D, H = 250.0, 235.0


def house(**kw):
    p = dict(log_count=6)
    p.update(kw)
    return compute_layout(rectangle(6000, 4000), LogParams(**p))


def test_default_sill_is_an_ordinary_log():
    a, b = house(), house(sill_kind="same")
    assert [lg.z for lg in a.logs] == [lg.z for lg in b.logs]
    assert not any(lg.sill for lg in a.logs)


def test_round_sill_is_thicker_and_courses_rise():
    lt = house(sill_kind="round")
    Ds = 1.2 * D
    rise = Ds - D
    ref = house()
    for w, wr in zip(lt.walls, ref.walls):
        s = w.logs[0]
        assert s.sill and s.section.radius == pytest.approx(Ds / 2)
        assert s.diameter == pytest.approx(Ds)
        if w.half_log_start:
            # half sill on the base plane, its top half a course below a whole sill's
            assert s.bottom_cut_z == 0.0 and s.bottom == pytest.approx(0.0)
            assert s.top == pytest.approx(Ds - H / 2)
        else:
            assert s.bottom == pytest.approx(0.0) and s.top == pytest.approx(Ds)
        for lg, lr in zip(w.logs[1:], wr.logs[1:]):
            assert lg.z == pytest.approx(lr.z + rise)
            assert not lg.sill
        # course 1 meets the sill as it would meet an ordinary log: same overlap
        assert s.top - w.logs[1].bottom == pytest.approx(D - H)
    # crossing walls stay half a course apart
    assert lt.walls[1].logs[2].z - lt.walls[0].logs[2].z == pytest.approx(-H / 2) or \
        lt.walls[1].logs[2].z - lt.walls[0].logs[2].z == pytest.approx(H / 2)


def test_trapezoid_section():
    s = sill_section("trapezoid", 300.0)
    assert s.height == pytest.approx(240.0)  # underside hewn flat by 0.2 Ds
    assert s.below == pytest.approx(90.0) and s.above == pytest.approx(150.0)
    lb = s.lateral_at(-90.0)
    assert lb[0] == pytest.approx(112.5) and lb[1] == pytest.approx(112.5)  # 0.75 Ds
    assert math.hypot(112.5, 90.0) < 150.0  # bottom corners inside the log
    # sides lean in: narrower higher up, the circle rounds the top
    assert s.lateral_at(0.0)[0] < 112.5
    assert s.lateral_at(100.0)[0] < s.lateral_at(0.0)[0]
    assert s.lateral_at(150.0 - 1e-9)[0] < 1.0
    assert s.u_left == pytest.approx(112.5, abs=1e-6)
    assert s.flat_sides and not s.is_round
    # area: trapezoid region bounded by the circle, by numeric integration
    a = C.section_area(s)
    ref = 0.0
    n = 20000
    for i in range(n):
        v = -90.0 + (i + 0.5) * 240.0 / n
        left, right = s.lateral_at(v)
        ref += (left + right) * 240.0 / n
    assert a == pytest.approx(ref, rel=1e-4)


def test_trapezoid_without_circle_area_exact():
    s = Section("x", None, 50.0, 50.0, 100.0, 100.0, 0.1)
    # widths 120 at v=-100, 80 at v=100: trapezoid area 200 * 100
    assert C.section_area(s) == pytest.approx(20000.0)


def test_whole_sills_at_different_heights():
    lt = house(sill_kind="round", half_sill=False)
    for w in lt.walls:
        s = w.logs[0]
        assert s.bottom_cut_z is None
        if w.half_log_start:
            assert s.bottom == pytest.approx(-H / 2)
        else:
            assert s.bottom == pytest.approx(0.0)
    # also for ordinary sills
    lt = house(half_sill=False)
    half = [w for w in lt.walls if w.half_log_start][0]
    assert half.logs[0].bottom == pytest.approx(-H / 2) and not half.logs[0].is_half


def test_foundation_follows_lower_sills():
    lt = house(half_sill=False, foundation="wall")
    for m, w in zip(lt.members, [w for w in lt.walls if not w.interior]):
        assert m.z_range[1] == pytest.approx(min(0.0, w.logs[0].bottom))


def test_notches_and_grooves_with_a_sill():
    for notch in ("saddle", "nordic", "enkelhak"):
        lt = house(sill_kind="trapezoid")
        plan = N.plan_notches(lt, notch)
        # the sill is a tool for course 1 (groove) and for crossing logs
        sills = {N.key(w.logs[0]) for w in lt.walls}
        assert any(c.lower in sills and c.kind == "groove" for c in plan.all_cuts)
        assert any(c.lower in sills and c.kind != "groove" for c in plan.all_cuts)
        assert not any("not valid" in x for x in plan.warnings)


def test_sill_ignored_with_dovetails():
    lt = house(sill_kind="round", profile_kind="square", flush_corners=True)
    assert not any(lg.sill for lg in lt.logs)
    assert any("dovetailed corners" in w for w in lt.warnings)


def test_gable_courses_continue_above_a_sill():
    lt = house(sill_kind="round", gable_walls=(1, 3))
    g = lt.walls[1].logs
    for a, b in zip(g[1:], g[2:]):
        assert b.z - a.z == pytest.approx(H)


def test_wall_height_mode_counts_the_sill():
    lt = house(log_count=None, wall_height=2000.0, sill_kind="round")
    assert lt.height <= 2000.0 + 1e-9
    assert lt.height + H > 2000.0


def test_cutlist_names_the_sill():
    lt = house(sill_kind="trapezoid")
    rows = C.log_rows(lt, N.plan_notches(lt))
    kinds = {r.kind for r in rows if r.course == 0}
    assert kinds == {"sill", "half sill"}
    half = [r for r in rows if r.kind == "half sill"][0]
    whole = [r for r in rows if r.kind == "sill"][0]
    assert half.raw_volume < whole.raw_volume * half.axis_length / whole.axis_length


def test_dovetail_joists():
    lt = house(beam_walls=(0, 2), floor_joists=True, joist_joint="dovetail")
    js = [m for m in lt.members if m.kind == "joist"]
    assert len(js) == 7
    m = js[0]
    xs = [p[0] for p in m.face]
    ys = [p[1] for p in m.face]
    # ends flush with the bearing sill's outer faces, full width at the ends
    assert min(ys) == pytest.approx(-D / 2) and max(ys) == pytest.approx(4000 + D / 2)
    end = [x for x, y in zip(xs, ys) if abs(y + D / 2) < 1e-6]
    assert max(end) - min(end) == pytest.approx(150.0)
    # neck one inch in on each side, one tail length (half the log width) in
    neck = [x for x, y in zip(xs, ys) if abs(y - (-D / 2 + D / 2)) < 1e-6]
    assert min(neck) == pytest.approx(min(end) + 25.4) or \
        max(neck) - min(neck) == pytest.approx(150.0)
    widths = sorted({round(max(xx for xx, yy in zip(xs, ys) if abs(yy - y) < 1e-6)
                           - min(xx for xx, yy in zip(xs, ys) if abs(yy - y) < 1e-6), 6)
                     for y in ys})
    assert widths[0] == pytest.approx(150.0 - 2 * 25.4) or 150.0 in widths
    assert m.extrude[2] == pytest.approx(200.0)
    plan = N.plan_notches(lt)
    hit = {k for k, rs in plan.removals.items() for r in rs if isinstance(r, N.MemberCut)}
    assert (0, 0) in hit and (0, 1) in hit


def test_dovetail_joist_that_does_not_fit_falls_back():
    lt = house(beam_walls=(0, 2), floor_joists=True, joist_joint="dovetail",
               joist_tail_taper=80.0)
    assert any("housed square" in w for w in lt.warnings)
    assert len(lt.members[0].face) == 4


def test_dovetail_joist_outline_is_simple():
    m = M.dovetail_joist("joist", (0.0, 0.0), (0.0, 1.0), 1000.0, 150.0, 0.0, 200.0,
                         100.0, 25.4)
    pts = [(p[0], p[1]) for p in m.face]
    area = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        area += x0 * y1 - x1 * y0
    # full body minus two triangles per tail per side
    assert abs(area) / 2 == pytest.approx(1000 * 150 - 4 * 0.5 * 100 * 25.4)
    assert math.isclose(m.length, 200.0)


def test_default_hewn_sill_is_wider_and_taller_than_the_logs():
    lt = house(sill_kind="trapezoid")
    s = lt.walls[0].logs[0].section
    assert s.radius == pytest.approx(1.4 * D / 2)
    assert s.u_left > D / 2 and s.height > D
    assert not any("narrower" in w for w in lt.warnings)


def test_ilba_projection_covers_the_wider_sill():
    for kind in ("round", "trapezoid"):
        lt = house(sill_kind=kind)
        assert not any("extension" in w for w in lt.warnings + N.plan_notches(lt).warnings)
