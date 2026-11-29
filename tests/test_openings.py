"""Openings planner tests (no FreeCAD needed)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0


def lay(n=8):
    return compute_layout(rectangle(6000, 4000), LogParams(diameter=D, course_height=H,
                                                           log_count=n))


def boxes(plan, what="opening"):
    return {k: [r for r in rs if isinstance(r, N.BoxCut) and r.what == what]
            for k, rs in plan.removals.items()}


def test_door_cuts_logs_in_its_height_range():
    lt = lay()
    door = N.Opening(wall=0, offset=2000, width=900, sill=0, height=2000,
                     slot_width=38, slot_depth=100)
    plan = N.plan_notches(lt, openings=[door])
    cut = {k for k, v in boxes(plan).items() if v}
    expect = {(0, lg.course) for lg in lt.walls[0].logs if lg.bottom < 2000 and lg.top > 0}
    assert cut == expect
    lg = lt.walls[0].logs[2]
    b = boxes(plan)[(0, 2)][0]
    # measured from the wall start point, which sits projection_start along the log
    assert b.s0 == pytest.approx(lt.walls[0].projection_start + 2000)
    assert b.s1 - b.s0 == pytest.approx(900)
    assert b.v0 == pytest.approx(0 - lg.z) and b.v1 == pytest.approx(2000 - lg.z)
    slots = boxes(plan, "slot")[(0, 2)]
    assert len(slots) == 2 and all(s.u1 - s.u0 == pytest.approx(38) for s in slots)
    assert slots[0].s1 == pytest.approx(b.s0) and slots[1].s0 == pytest.approx(b.s1)


def test_openings_stay_out_of_tools():
    lt = lay()
    plan = N.plan_notches(lt, openings=[N.Opening(0, 2000, 900, 0, 2000)])
    for c in plan.all_cuts:
        assert not any(isinstance(r, N.BoxCut) for r in plan.tool_removals(c))


def test_opening_warnings():
    lt = lay()
    near = N.plan_notches(lt, openings=[N.Opening(0, 100, 900, 0, 2000)])
    assert any("5.F" in w for w in near.warnings)
    ok = N.plan_notches(lt, openings=[N.Opening(0, 2000, 900, 0, 2000)])
    assert not any("5.F" in w for w in ok.warnings)
    bad = N.plan_notches(lt, openings=[N.Opening(7, 0, 900, 0, 2000)])
    assert any("does not exist" in w for w in bad.warnings)
    tall = N.plan_notches(lt, openings=[N.Opening(0, 2000, 900, 0, 9000)])
    assert any("above the wall top" in w for w in tall.warnings)


def test_sliver_warning_exact():
    lt = lay()
    lg = lt.walls[0].logs[3]
    top = lg.top - 20  # leaves a 20 mm sliver on top of log 3
    plan = N.plan_notches(lt, openings=[N.Opening(0, 2000, 900, 0, top)])
    assert any("keep only 20 mm above" in w for w in plan.warnings)
    b = [r for r in plan.removals[(0, 3)] if isinstance(r, N.BoxCut)][0]
    assert b.v1 > lg.top - lg.z  # cut through (K3 minimum residue)


def test_settling_space_raises_the_cut_and_warns_when_short():
    from freecad.knut.layout import LogParams, compute_layout, rectangle
    lt = compute_layout(rectangle(6000, 4000), LogParams(log_count=12))
    op = N.Opening(wall=0, offset=2000, width=900, sill=0, height=2000)
    plan = N.plan_notches(lt, openings=[op])
    assert any("settling space 0 mm is below 3 %" in w for w in plan.warnings)
    op2 = N.Opening(wall=0, offset=2000, width=900, sill=0, height=2000, settling=60)
    plan2 = N.plan_notches(lt, openings=[op2])
    assert not any("settling" in w for w in plan2.warnings)
    tops = [r.v1 + lt.walls[0].logs[k[1]].z for k, rs in plan2.removals.items()
            for r in rs if isinstance(r, N.BoxCut) and r.what == "opening"]
    assert max(tops) >= 2060 - 1e-6  # (the sliver rule may cut a thin log through)
    lt.params.settling_allowance = 0.0
    assert not any("settling" in w for w in N.plan_notches(lt, openings=[op]).warnings)


def test_bucks_fill_the_slot_and_line_the_jambs():
    from freecad.knut.layout import LogParams, compute_layout, rectangle
    lt = compute_layout(rectangle(6000, 4000), LogParams(log_count=12))
    op = N.Opening(wall=0, offset=2000, width=900, sill=0, height=2000, slot_width=50,
                   slot_depth=100, settling=60, buck=45)
    bucks = N.opening_bucks(lt, op)
    assert len(bucks) == 2
    poly, z0, z1 = bucks[0]
    xs = sorted({round(x, 6) for x, y in poly})
    ys = sorted({round(y, 6) for x, y in poly})
    assert xs == [1900, 2000, 2045]  # comb into the log ends, flange into the opening
    assert ys == [-125, -25, 25, 125]
    assert (z0, z1) == (0.0, 2000.0)  # settling space above stays open
    poly2 = bucks[1][0]
    assert sorted({round(x, 6) for x, y in poly2}) == [2855, 2900, 3000]
    assert N.opening_bucks(lt, N.Opening(wall=0, offset=2000, width=900, sill=0,
                                         height=2000)) == []


# -- openings relative to the wall (anchors, courses) -----------------------


def test_anchor_end_and_centre_follow_the_wall_length():
    for L in (6000.0, 7000.0):
        lt = compute_layout(rectangle(L, 4000), LogParams(diameter=D, course_height=H,
                                                          log_count=8))
        end = N.resolve_opening(lt, N.Opening(wall=0, offset=1200, width=1000, sill=800,
                                              height=1000, anchor=N.ANCHOR_END))
        mid = N.resolve_opening(lt, N.Opening(wall=0, offset=-300, width=1000, sill=800,
                                              height=1000, anchor=N.ANCHOR_CENTRE))
        assert end.offset == pytest.approx(L - 2200)
        assert mid.offset == pytest.approx(L / 2 - 500 - 300)
        assert end.resolved and mid.resolved and not end.notes


def test_start_anchor_absolute_is_unchanged():
    lt = lay()
    op = N.Opening(wall=0, offset=1000, width=900, sill=800, height=1200, settling=30)
    assert N.resolve_opening(lt, op) is op


def test_courses_follow_course_height_and_log_count():
    for h, n in ((235.0, 10), (220.0, 12)):
        lt = compute_layout(rectangle(6000, 4000), LogParams(diameter=D, course_height=h,
                                                             log_count=n))
        logs = lt.walls[0].logs
        op = N.resolve_opening(lt, N.Opening(wall=0, offset=1000, width=900, sill=0,
                                             height=0, sill_course=2, head_course=7,
                                             settling_rate=3.0))
        assert op.sill == pytest.approx(logs[2].bottom)
        cut = logs[7].top - logs[2].bottom
        assert op.cut_height == pytest.approx(cut)
        assert op.height == pytest.approx(cut / 1.03)
        assert not op.notes
        plan = N.plan_notches(lt, openings=[op])
        assert not [w for w in plan.warnings if "keep only" in w]


def test_manual_settling_with_courses():
    lt = lay(10)
    op = N.resolve_opening(lt, N.Opening(wall=0, offset=1000, width=900, sill=0, height=0,
                                         sill_course=2, head_course=7, settling=50))
    assert op.settling == 50 and op.cut_height == pytest.approx(
        lt.walls[0].logs[7].top - lt.walls[0].logs[2].bottom)


def test_courses_that_no_longer_exist_are_clamped_and_reported():
    lt = lay(6)
    op = N.Opening(wall=0, offset=1000, width=900, sill=0, height=0, sill_course=2,
                   head_course=7, name="W")
    r = N.resolve_opening(lt, op)
    assert any("head course 7 no longer exists" in w for w in r.notes)
    assert r.cut_height == pytest.approx(lt.walls[0].logs[5].top - lt.walls[0].logs[2].bottom)
    plan = N.plan_notches(lt, openings=[op])
    assert any("no longer exists" in w for w in plan.warnings)
    assert any("no whole log is left above" in w for w in plan.warnings)


def test_end_anchor_past_the_start_on_a_short_wall_warns():
    lt = compute_layout(rectangle(2000, 4000), LogParams(diameter=D, course_height=H,
                                                         log_count=8))
    op = N.Opening(wall=0, offset=1200, width=1000, sill=800, height=900,
                   anchor=N.ANCHOR_END, name="W")
    plan = N.plan_notches(lt, openings=[op])
    assert any("runs past the wall axis" in w for w in plan.warnings)


def test_buck_and_list_use_the_resolved_position():
    lt = lay(10)
    op = N.Opening(wall=0, offset=0, width=1000, sill=0, height=0, sill_course=2,
                   head_course=6, settling_rate=3.0, buck=50, anchor=N.ANCHOR_CENTRE)
    r = N.resolve_opening(lt, op)
    a = N.opening_bucks(lt, op)
    b = N.opening_bucks(lt, r)
    assert a == b and a[0][1] == pytest.approx(lt.params.base + r.sill)


def test_auto_settling_alone_is_resolved():
    lt = lay()
    op = N.resolve_opening(lt, N.Opening(wall=0, offset=1000, width=900, sill=0,
                                         height=2000, settling_rate=3.0))
    assert op.settling == pytest.approx(60.0) and op.resolved
