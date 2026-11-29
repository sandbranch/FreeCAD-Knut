"""T-junction (interior wall) tests (no FreeCAD needed)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0
P = LogParams(diameter=D, course_height=H, log_count=4)


def lay(extra, **kw):
    p = LogParams(diameter=D, course_height=H, log_count=4, **kw)
    return compute_layout(rectangle(6000, 4000), p, extra_walls=extra)


def test_interior_wall_across_the_house():
    lt = lay([((3000, 0), (3000, 4000))])
    assert len(lt.walls) == 5
    t = lt.walls[4]
    assert t.interior
    tees = [c for c in lt.corners if c.kind == "tee"]
    assert [(c.wall_in, c.wall_out) for c in tees] == [(4, 0), (4, 2)]
    # half a course off its hosts (walls 0 and 2 start whole)
    assert t.half_log_start != lt.walls[0].half_log_start
    assert lt.walls[0].junctions == [pytest.approx(3000)]
    # through: projects past both hosts like a corner
    assert t.projection_start == pytest.approx(D / 2 + 230)
    assert lt.warnings == []


def test_blind_tee_stops_at_axis():
    lt = lay([((3000, 0), (3000, 2000))], tee_joint="blind")
    t = lt.walls[4]
    assert t.projection_start == 0.0 and t.projection_end == 0.0
    assert t.logs[0].start[1] == pytest.approx(0.0)


def test_tee_notches_cut_both_ways():
    lt = lay([((3000, 0), (3000, 4000))])
    plan = N.plan_notches(lt)
    tee_ids = {c.index for c in lt.corners if c.kind == "tee"}
    cuts = [c for c in plan.all_cuts if c.corner in tee_ids]
    # each junction column has 2n logs (n host + n interior) alternating: 2n-1 crossings
    assert len(cuts) == 2 * (2 * 4 - 1)
    assert any(c.upper[0] == 4 for c in cuts) and any(c.upper[0] == 0 for c in cuts)
    assert plan.warnings == []


def test_free_and_parity_warnings():
    free = lay([((1000, 1000), (2000, 1000))])
    assert any("stands free" in w for w in free.warnings)
    # ends on wall 0 (whole) and wall 1 (half): one junction at equal elevations
    odd = lay([((3000, 0), (6000, 2000))])
    assert any("same course parity" in w for w in odd.warnings)


def test_dovetail_tee_falls_back():
    p = dict(profile_kind="square", profile_width=200.0, flush_corners=True)
    lt = lay([((3000, 0), (3000, 4000))], **p)
    plan = N.plan_notches(lt, N.NOTCH_DOVETAIL)
    assert any("cannot pass through" in w for w in plan.warnings)
    assert not [r for r in plan.all_removals if isinstance(r, N.PlaneHak) and r.corner >= 4]


def test_blind_dovetail_tee():
    p = dict(profile_kind="square", profile_width=200.0, flush_corners=True, tee_joint="blind")
    lt = lay([((3000, 0), (3000, 4000))], **p)
    plan = N.plan_notches(lt, N.NOTCH_DOVETAIL)
    assert not any("pass through" in w for w in plan.warnings)
    tee = [c.index for c in lt.corners if c.kind == "tee"]
    hs = [r for r in plan.all_removals if isinstance(r, N.PlaneHak) and r.corner in tee]
    assert hs
    for h in hs:
        if h.tb > 0:  # interior over host: host footprint = interior width, ends at the axis
            assert (h.a0, h.a1, h.b1) == (-100.0, 100.0, 0.0) and h.ta == 0
        else:  # host over interior: flat
            assert h.ta == 0 and h.tb == 0 and h.a1 == 0.0
    assert {h.tb > 0 for h in hs} == {True, False}


def test_tee_close_to_a_corner_warns():
    lt = lay([((300, 0), (300, 4000))])
    assert any("from a corner or another junction" in w for w in lt.warnings)
    lt = lay([((3000, 0), (3000, 4000))])
    assert not any("from a corner" in w for w in lt.warnings)
    lt = lay([((3000, 0), (3000, 4000)), ((3200, 0), (3200, 4000))])
    assert any("another junction" in w for w in lt.warnings)


def test_dlog_interior_walls_flat_both_sides():
    from freecad.knut.layout import INTERIOR_SAME, PROFILE_DLOG, PROFILE_TWO_SIDED

    lt = lay([((3000, 0), (3000, 4000))], profile_kind=PROFILE_DLOG, profile_width=200)
    outer, inner = lt.walls[0].logs[1].section, lt.walls[4].logs[1].section
    assert outer.kind == PROFILE_DLOG and not outer.flat_sides
    # both faces flat, 200 thick like the outer walls, centred, same top/bottom
    assert inner.kind == PROFILE_TWO_SIDED and inner.flat_sides
    assert inner.u_left == pytest.approx(100) and inner.u_right == pytest.approx(100)
    assert inner.above == outer.above and inner.below == outer.below
    assert lt.walls[4].logs[1].z == pytest.approx(lt.walls[4].logs[1].z)
    # the old behaviour on request
    ls = lay([((3000, 0), (3000, 4000))], profile_kind=PROFILE_DLOG, profile_width=200,
             interior_section=INTERIOR_SAME)
    assert ls.walls[4].logs[1].section == ls.walls[0].logs[1].section
    # symmetric profiles are unaffected
    lr = lay([((3000, 0), (3000, 4000))])
    assert lr.walls[4].logs[1].section == lr.walls[0].logs[1].section
    # the plan stays notchable: every tee crossing gets cuts
    plan = N.plan_notches(lt, N.NOTCH_SADDLE)
    assert any(c.upper[0] == 4 or c.lower[0] == 4 for c in plan.all_cuts)
