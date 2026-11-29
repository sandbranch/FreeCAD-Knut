"""Tests for the profile system (no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import (  # noqa: E402
    INF, LayoutError, LogParams, Profile, compute_layout, rectangle,
)

D, H, W = 250.0, 235.0, 200.0


def lay(kind, **kw):
    kw.setdefault("log_count", 3)
    return compute_layout(rectangle(4000, 3000),
                          LogParams(diameter=D, course_height=H, profile_kind=kind,
                                    profile_width=W, **kw))


def test_round_section_is_plain_circle():
    s = Profile("round", D).section(H)
    assert s.is_round and s.height == D and s.width == D and s.half_width == D / 2


def test_two_sided_section():
    s = Profile("two_sided", D, W).section(H)
    assert not s.is_round and s.flat_sides and not s.flat_top
    assert s.width == W and s.height == D
    l, r = s.lateral_at(0.0)
    assert l == r == W / 2
    # near the top the circle is narrower than the faces
    l, r = s.lateral_at(120.0)
    assert l == pytest.approx(math.sqrt(125 ** 2 - 120 ** 2))


def test_dlog_flat_on_inside():
    s = Profile("dlog", D, W).section(H, inside_left=True)
    assert s.left == W - D / 2 and s.right == INF
    assert s.width == pytest.approx(W)
    m = Profile("dlog", D, W).section(H, inside_left=False)
    assert m.right == W - D / 2 and m.left == INF


def test_square_section_defaults_to_course_height():
    s = Profile("square", D, W).section(H)
    assert s.radius is None and s.height == H and s.width == W
    assert s.flat_top and s.flat_bottom and s.flat_sides
    s2 = Profile("square", D, W, 180.0).section(H)
    assert s2.height == 180.0
    wane = Profile("square", D, W, wane=True).section(H)
    assert wane.radius == D / 2
    assert wane.lateral_at(H / 2 - 1)[0] < W / 2


def test_profile_checks():
    with pytest.raises(LayoutError):
        Profile("two_sided", D, 260.0).check(H)
    with pytest.raises(LayoutError):
        Profile("dlog", D, 100.0).check(H)
    assert Profile("square", 400.0, 200.0, 200.0, wane=True).check(H)  # no wane left


def test_layout_uses_profile_height_and_inside():
    sq = lay("square")
    w0 = sq.walls[0]
    assert w0.logs[0].bottom == pytest.approx(0.0)
    assert w0.logs[1].bottom == pytest.approx(w0.logs[0].top)  # flat on flat
    # CCW rectangle: D-log flat inside on the left of every wall
    dl = lay("dlog")
    assert all(w.logs[0].section.left == W - D / 2 for w in dl.walls)
    cw = compute_layout(list(reversed(rectangle(4000, 3000))),
                        LogParams(diameter=D, course_height=H, profile_kind="dlog",
                                  profile_width=W, log_count=2))
    assert all(w.logs[0].section.right == W - D / 2 for w in cw.walls)


def test_ilba_projection_follows_plan_width():
    sq = lay("square")
    assert sq.walls[0].projection_start == pytest.approx(W / 2 + 230)
    assert lay("round").walls[0].projection_start == pytest.approx(D / 2 + 230)


def test_section_groove():
    s = Profile("round", D).section(H)
    assert N.section_groove(s, H) == pytest.approx((N.groove_width(D, H), D - H))
    narrow = Profile("two_sided", D, 60.0).section(H)
    w, dep = N.section_groove(narrow, H)
    assert w == pytest.approx(60.0) and dep == pytest.approx(D - H)
    sq = Profile("square", D, W).section(H)
    assert N.section_groove(sq, H) == (0.0, 0.0)


def test_square_has_no_grooves_and_refuses_nordic():
    plan = N.plan_notches(lay("square"), N.NOTCH_NORDIC)
    assert not [c for c in plan.all_cuts if c.kind == "groove"]
    assert any("not valid for the 'square' profile" in w for w in plan.warnings)
    assert not plan.removals  # fell back to the saddle rule, no necks


def test_valid_notch_table_covers_every_profile():
    from freecad.knut.layout import PROFILE_KINDS
    assert set(N.VALID_NOTCHES) == set(PROFILE_KINDS)
    for kind in PROFILE_KINDS:
        assert N.NOTCH_SADDLE in N.VALID_NOTCHES[kind]


def test_defaults_give_no_warnings_for_every_profile():
    for kind in ("round", "dlog", "two_sided", "square"):
        lt = lay(kind)
        plan = N.plan_notches(lt)
        assert lt.warnings == [] and plan.warnings == [], kind


def test_square_shorter_course_warns():
    lt = compute_layout(rectangle(4000, 3000),
                        LogParams(diameter=D, course_height=H, profile_kind="square",
                                  profile_width=W, profile_height=250.0, log_count=2))
    plan = N.plan_notches(lt)
    assert any("flat on flat" in w for w in plan.warnings)


def test_dovetail_plan_square():
    lt = compute_layout(rectangle(4000, 3000),
                        LogParams(diameter=D, course_height=H, profile_kind="square",
                                  profile_width=W, log_count=3, flush_corners=True))
    # flush: logs end at the crossing wall's outer face
    assert lt.walls[0].projection_start == pytest.approx(W / 2)
    plan = N.plan_notches(lt, N.NOTCH_DOVETAIL)
    planes = [r for r in plan.all_removals if isinstance(r, N.PlaneHak)]
    cuts = [c for c in plan.all_cuts if c.kind == N.NOTCH_DOVETAIL]
    assert len(planes) == len(cuts) == 4 * (2 * 3 - 1)
    t = math.tan(math.radians(N.DEFAULT_DOVETAIL_SLOPE))
    assert all(r.ta == pytest.approx(t) and r.tb == pytest.approx(t) for r in planes)
    # no ILBA extension warning (dovetails exempt), slope fits
    assert plan.warnings == []
    half = N.plan_notches(lt, N.NOTCH_HALF_DOVETAIL)
    assert all(r.ta == 0.0 for r in half.all_removals if isinstance(r, N.PlaneHak))
    # Outward vectors point to each log's end at the corner
    r = planes[0]
    lo = next(lg for lg in lt.logs if any(x is r for x in plan.removals_for(lg)))
    c = lt.corners[r.corner]
    end = lo.end if lo.end_corner == c.index else lo.start
    v = (end[0] - c.point[0], end[1] - c.point[1])
    assert v[0] * r.e_lo[0] + v[1] * r.e_lo[1] > 0


def test_dovetail_validity_and_flush():
    assert N.flush_corners(N.NOTCH_DOVETAIL, "square")
    assert N.flush_corners(N.NOTCH_HALF_DOVETAIL, "two_sided")
    assert not N.flush_corners(N.NOTCH_DOVETAIL, "round")
    assert N.effective_notch(N.NOTCH_DOVETAIL, "dlog") == N.NOTCH_SADDLE
    plan = N.plan_notches(lay("round"), N.NOTCH_DOVETAIL)
    assert any("not valid for the 'round' profile" in w for w in plan.warnings)


def test_dovetail_steep_slope_warns_and_skew_falls_back():
    lt = compute_layout(rectangle(4000, 3000),
                        LogParams(diameter=D, course_height=H, profile_kind="square",
                                  profile_width=W, log_count=2, flush_corners=True))
    plan = N.plan_notches(lt, N.NOTCH_DOVETAIL, dovetail_slope=30)
    assert any("smaller slope" in w for w in plan.warnings)
    pts = [(0, 0), (4000, 0), (5000, 2000), (1000, 2000)]
    sk = compute_layout(pts, LogParams(diameter=D, course_height=H, profile_kind="square",
                                       profile_width=W, log_count=2, flush_corners=True))
    plan = N.plan_notches(sk, N.NOTCH_DOVETAIL)
    # 63.4 degrees: built, with the square-end warning
    assert any("skewed dovetail" in w for w in plan.warnings)
    assert [r for r in plan.all_removals if isinstance(r, N.PlaneHak)]
    sharp = [(0, 0), (4000, 0), (9000, 1500), (5000, 1500)]
    sk = compute_layout(sharp, LogParams(diameter=D, course_height=H, profile_kind="square",
                                         profile_width=W, log_count=2, flush_corners=True))
    plan = N.plan_notches(sk, N.NOTCH_DOVETAIL)
    assert any("between 30 and 150" in w for w in plan.warnings)
