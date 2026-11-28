"""Tests for the notch planner (no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 220.0


def lay_rect(**kw):
    kw.setdefault("log_count", 4)
    return compute_layout(rectangle(6000, 4000), LogParams(diameter=D, course_height=H, **kw))


def test_groove_width_is_chord_of_two_circles():
    # Circles of radius R, centres H apart: chord half width sqrt(R^2 - (H/2)^2).
    R = D / 2
    assert N.groove_width(D, H) == pytest.approx(2 * math.sqrt(R * R - (H / 2) ** 2))
    assert N.groove_width(D, H) == pytest.approx(math.sqrt(D * D - H * H))
    assert N.groove_depth(D, H) == pytest.approx(30.0)
    assert N.groove_width(D, D) == 0.0 and N.groove_depth(D, 260) == 0.0


def test_ilba_groove_limit_course_height():
    hmin = N.max_course_height_gap(D)
    assert N.groove_width(D, hmin) == pytest.approx(3 / 8 * D)
    assert 231 < hmin < 232


def test_saddle_depth_matches_k3_formula():
    # K3-Cottage: total notch depth = Height - HRow/2 (all of it on the bottom when hUp = 0)
    assert N.saddle_depth(D, H) == pytest.approx(D - H / 2)


def test_notch_half_extent():
    assert N.notch_half_extent(D, D, 90) == pytest.approx(D / 2)
    assert N.notch_half_extent(D, D, -90) == pytest.approx(D / 2)
    # 60 degrees: R/sin60 + R*cot60 = R*(1+cos60)/sin60 = R*sqrt(3)
    assert N.notch_half_extent(D, D, 60) == pytest.approx(D / 2 * math.sqrt(3))
    assert N.notch_half_extent(D, D, 120) == pytest.approx(D / 2 * math.sqrt(3))


def test_rectangle_cut_counts():
    n = 4
    lay = lay_rect(log_count=n)
    plan = N.plan_notches(lay)
    grooves = [c for c in plan.all_cuts if c.kind == "groove"]
    saddles = [c for c in plan.all_cuts if c.kind == "saddle"]
    # n-1 grooves per wall
    assert len(grooves) == 4 * (n - 1)
    # each corner column has 2n logs alternating walls: 2n-1 crossings
    assert len(saddles) == 4 * (2 * n - 1)
    assert all(c.notch == "saddle" for c in lay.corners)


def test_upper_is_always_higher_and_column_is_alternating():
    lay = lay_rect(log_count=3)
    by_key = {N.key(lg): lg for lg in lay.logs}
    plan = N.plan_notches(lay)
    for c in plan.all_cuts:
        up, lo = by_key[c.upper], by_key[c.lower]
        assert up.z > lo.z
        if c.kind == "saddle":
            assert up.z - lo.z == pytest.approx(H / 2)
            assert up.wall != lo.wall
        else:
            assert up.z - lo.z == pytest.approx(H)
            assert up.wall == lo.wall


def test_half_log_and_bottom_whole_log_get_no_groove():
    lay = lay_rect(log_count=3)
    plan = N.plan_notches(lay)
    for w in lay.walls:
        bottom = w.logs[0]
        assert not [c for c in plan.cuts_for(bottom) if c.kind == "groove"]
    # The half log (lowest in its corner columns) gets nothing at all.
    half = lay.walls[1].logs[0]
    assert half.bottom_cut_z is not None and plan.cuts_for(half) == []
    # The whole bottom log of wall 0 is cupped over both half logs.
    w0 = plan.cuts_for(lay.walls[0].logs[0])
    assert sorted(c.corner for c in w0) == [0, 1]


def test_top_log_is_cupped_over_top_of_half_start_wall():
    n = 5
    lay = lay_rect(log_count=n)
    plan = N.plan_notches(lay)
    top = lay.walls[0].logs[-1]
    cups = [c for c in plan.cuts_for(top) if c.kind == "saddle"]
    assert sorted(c.lower for c in cups) == [(1, n - 1), (3, n - 1)]
    # The top log is never a tool: nothing sits on it.
    for c in plan.all_cuts:
        assert c.lower != (0, n - 1)


def test_saddle_tool_span_covers_footprint_and_stays_on_the_log():
    lay = lay_rect(log_count=2)
    by_key = {N.key(lg): lg for lg in lay.logs}
    plan = N.plan_notches(lay)
    for c in plan.all_cuts:
        lo = by_key[c.lower]
        if c.kind == "groove":
            assert c.s0 < 0 and c.s1 > lo.length
            continue
        assert 0 <= c.s0 < c.s1 <= lo.length
        corner = lay.corners[c.corner]
        sc = N._axis_param(lo, corner.point)
        assert c.s0 <= sc - D / 2 and c.s1 >= sc + D / 2


def test_notch_none_has_only_grooves():
    lay = lay_rect()
    plan = N.plan_notches(lay, N.NOTCH_NONE)
    assert {c.kind for c in plan.all_cuts} == {"groove"}
    plan = N.plan_notches(lay, N.NOTCH_NONE, long_groove=False)
    assert plan.all_cuts == []
    with pytest.raises(ValueError):
        N.plan_notches(lay, "dovetail-ish")


def test_groove_width_warning():
    plan = N.plan_notches(lay_rect())  # H = 220 < 231.8
    assert any("3/8 D" in w for w in plan.warnings)
    lay = compute_layout(rectangle(6000, 4000),
                         LogParams(diameter=D, course_height=235, log_count=3))
    assert not any("3/8 D" in w for w in N.plan_notches(lay).warnings)


def test_projection_warning_below_ilba():
    # 1.4 D = 350; extension past notch edge = 350 - 125 = 225 < 230
    plan = N.plan_notches(lay_rect(projection_mode="factor"))
    assert sum("ILBA's minimum" in w for w in plan.warnings) == 4
    # Default ILBA mode: exactly 230 past the notch edge, no warning
    assert not any("ILBA's minimum" in w for w in N.plan_notches(lay_rect()).warnings)
    plan = N.plan_notches(lay_rect(projection_mode="factor", projection_factor=1.5))
    assert not any("ILBA's minimum" in w for w in plan.warnings)
    plan = N.plan_notches(lay_rect(projection=400))
    assert not any("ILBA's minimum" in w for w in plan.warnings)
    # No notches, no notch-edge warning
    plan = N.plan_notches(lay_rect(projection_mode="factor"), N.NOTCH_NONE)
    assert not any("ILBA's minimum" in w for w in plan.warnings)


def test_defaults_give_no_warnings():
    """Default LogParams pass every ILBA check, square and skewed."""
    from freecad.knut.layout import LogParams as LP

    lay = compute_layout(rectangle(6000, 4000), LP())
    assert lay.warnings == [] and N.plan_notches(lay).warnings == []
    a, b = 6000.0, 4000.0
    pts = [(0, 0), (a, 0), (a + b * 0.5, b * math.sqrt(3) / 2), (b * 0.5, b * math.sqrt(3) / 2)]
    lay = compute_layout(pts, LP())
    assert N.plan_notches(lay).warnings == []


def test_same_elevation_corner_is_reported_not_notched():
    tri = [(0, 0), (5000, 0), (2500, 4000)]
    lay = compute_layout(tri, LogParams(diameter=D, course_height=H, log_count=3))
    plan = N.plan_notches(lay)
    assert any("same elevation" in w for w in plan.warnings)
    bad = [c for c in lay.corners
           if lay.walls[c.wall_in].half_log_start == lay.walls[c.wall_out].half_log_start]
    assert len(bad) == 1
    by_key = {N.key(lg): lg for lg in lay.logs}
    for c in plan.all_cuts:
        if c.corner == bad[0].index:
            assert by_key[c.upper].z != by_key[c.lower].z


def test_non_orthogonal_plan_60_120():
    # Parallelogram with 60 and 120 degree corners.
    a, b = 6000.0, 4000.0
    pts = [(0, 0), (a, 0), (a + b * 0.5, b * math.sqrt(3) / 2), (b * 0.5, b * math.sqrt(3) / 2)]
    lay = compute_layout(pts, LogParams(diameter=D, course_height=H, log_count=3,
                                        projection=600))
    angles = sorted(round(abs(c.angle_deg)) for c in lay.corners)
    assert angles == [60, 60, 120, 120]
    plan = N.plan_notches(lay)
    by_key = {N.key(lg): lg for lg in lay.logs}
    saddles = [c for c in plan.all_cuts if c.kind == "saddle"]
    assert len(saddles) == 4 * 5
    reach = D / 2 * math.sqrt(3)
    for c in saddles:
        lo = by_key[c.lower]
        sc = N._axis_param(lo, lay.corners[c.corner].point)
        assert c.s0 <= sc - reach + 1e-6 and c.s1 >= sc + reach - 1e-6
    # 600 - 125*sqrt(3) = 383 > 230: no extension warning
    assert not any("ILBA's minimum" in w for w in plan.warnings)


def test_notches_core_does_not_import_freecad():
    src = open(N.__file__).read()
    assert "import FreeCAD" not in src and "import Part" not in src


def test_ilba_groove_depth_and_uncut_checks():
    # Defaults: depth 30 <= 62.5, uncut H/2 = 110 >= 83: no such warnings.
    plan = N.plan_notches(lay_rect())
    assert not any("1/4 D" in w or "1/3 D" in w for w in plan.warnings)
    assert N.saddle_uncut(D, H) == pytest.approx(H / 2)
    # Deep groove and shallow course: D 250, H 150 -> depth 100 > 62.5,
    # uncut 75 < 83.3
    lay = compute_layout(rectangle(6000, 4000),
                         LogParams(diameter=D, course_height=150, log_count=3))
    ws = N.plan_notches(lay).warnings
    assert any("1/4 D" in w for w in ws) and any("1/3 D" in w for w in ws)
    # Very shallow groove: H close to D -> narrower than 63 mm
    lay = compute_layout(rectangle(6000, 4000),
                         LogParams(diameter=D, course_height=245, log_count=3))
    assert any("below ILBA's minimum of 63" in w for w in N.plan_notches(lay).warnings)


def test_hup_moves_part_of_the_notch_onto_the_lower_log():
    lay = compute_layout(rectangle(4000, 3000), LogParams(log_count=3))
    plan = N.plan_notches(lay, notch_top_depth=40)
    by_key = {N.key(lg): lg for lg in lay.logs}
    haks = [r for r in plan.all_removals if isinstance(r, N.TopHak)]
    saddles = [c for c in plan.all_cuts if c.kind == "saddle"]
    # One top hak on the lower log for every saddle crossing
    assert len(haks) == len(saddles) == 4 * 5
    pairs = {(r.upper, lk) for lk, rs in plan.removals.items() for r in rs}
    assert pairs == {(c.upper, c.lower) for c in saddles}
    for lk, rs in plan.removals.items():
        for r in rs:
            assert r.z_m == pytest.approx(by_key[lk].top - 40) and r.hexagon is None
    # Each saddle tool takes off exactly the lower log's hak for that corner
    for c in saddles:
        assert [r.upper for r in plan.tool_removals(c)] == [c.upper]
    assert any("ILBA 3.A" in w for w in plan.warnings)
    # hUp 0 keeps the step 2 plan: no removals at all
    assert N.plan_notches(lay).removals == {}


def test_hup_is_clamped_to_the_overlap():
    lay = compute_layout(rectangle(4000, 3000), LogParams(log_count=2))
    plan = N.plan_notches(lay, notch_top_depth=999)
    assert any("clamped" in w for w in plan.warnings)
    by_key = {N.key(lg): lg for lg in lay.logs}
    for lk, rs in plan.removals.items():
        for r in rs:
            assert r.z_m == pytest.approx(by_key[r.upper].bottom)


def test_neck_hexagon_vertices_on_the_circle():
    D_, H_ = 220.0, 200.7
    h = N.neck_hexagon(D_, H_, 140 / 220)
    # Bjork's example: 90 mm top/bottom width, 140 mm middle width
    assert h.top_w == pytest.approx(90, abs=0.5) and h.mid_w == pytest.approx(140)
    for a, v in h.vertices():
        r = math.hypot(a, v)
        assert r <= D_ / 2 + 1e-9
    assert math.hypot(h.top_w / 2, h.half_h) == pytest.approx(D_ / 2)
    # Clipping at mid height keeps the top half: 4 points, widest at the floor
    top = h.clipped_above(0.0)
    assert len(top) == 4 and min(v for _, v in top) == pytest.approx(0)
    q = h.clipped_above(h.half_h / 2)
    assert {round(v, 9) for _, v in q} == {round(h.half_h / 2, 9), round(h.half_h, 9)}


def test_nordic_plan():
    n = 3
    lay = compute_layout(rectangle(4000, 3000), LogParams(log_count=n))
    plan = N.plan_notches(lay, N.NOTCH_NORDIC)
    by_key = {N.key(lg): lg for lg in lay.logs}
    necks = [r for r in plan.all_removals if isinstance(r, N.Neck)]
    haks = [r for r in plan.all_removals if isinstance(r, N.TopHak)]
    cuts = [c for c in plan.all_cuts if c.kind == "nordic"]
    # Every log is necked at both of its corners
    assert len(necks) == 4 * n * 2
    assert len(haks) == len(cuts) == 4 * (2 * n - 1)
    for lk, rs in plan.removals.items():
        for r in rs:
            if isinstance(r, N.TopHak):
                lo, up = by_key[lk], by_key[r.upper]
                assert r.z_m == pytest.approx((lo.z + up.z) / 2)
                assert r.hexagon is not None
    # Neck spans the crossing footprint (D/2 each side at 90 degrees)
    for r in necks:
        assert r.s1 - r.s0 == pytest.approx(lay.params.diameter)
    # Nordic tools carry the lower log's neck and its hak for that corner
    for c in cuts:
        kinds = sorted(type(r).__name__ for r in plan.tool_removals(c))
        assert kinds == ["Neck", "TopHak"]
    # Defaults: ILBA's groove limit and KNL-002's 45 % cannot both hold
    assert any("KNL-002" in w for w in plan.warnings)
    lay2 = compute_layout(rectangle(4000, 3000), LogParams(course_height=220, log_count=2))
    w2 = N.plan_notches(lay2, N.NOTCH_NORDIC).warnings
    assert not any("KNL-002" in w for w in w2) and any("3/8 D" in w for w in w2)


def test_notch_gap_planning():
    lay = compute_layout(rectangle(4000, 3000), LogParams(log_count=2))
    by_key = {N.key(lg): lg for lg in lay.logs}
    # Nordic: lower loses down to z_m - g/2, the tool keeps up to z_m + g/2
    plan = N.plan_notches(lay, N.NOTCH_NORDIC, notch_gap=10)
    for lk, rs in plan.removals.items():
        for r in rs:
            if isinstance(r, N.TopHak):
                zm = (by_key[lk].z + by_key[r.upper].z) / 2
                assert r.z_m == pytest.approx(zm - 5) and r.tool_floor == pytest.approx(zm + 5)
    # Plain saddle: the gap rides on the cut (crown gap), no removals
    plan = N.plan_notches(lay, notch_gap=8)
    assert plan.removals == {}
    assert {c.gap for c in plan.all_cuts if c.kind == "saddle"} == {8.0}
    assert {c.gap for c in plan.all_cuts if c.kind == "groove"} == {0.0}
    # Saddle with hUp: split around the hUp floor
    plan = N.plan_notches(lay, notch_top_depth=40, notch_gap=10)
    for lk, rs in plan.removals.items():
        for r in rs:
            assert r.z_m == pytest.approx(by_key[lk].top - 45)
            assert r.tool_floor == pytest.approx(by_key[lk].top - 35)
    assert all(c.gap == 0 for c in plan.all_cuts)
    # Default: no gap anywhere
    plan = N.plan_notches(lay, N.NOTCH_NORDIC)
    assert all(r.z_tool is None for r in plan.all_removals if isinstance(r, N.TopHak))
    assert any("loose" in w for w in N.plan_notches(lay, notch_gap=100).warnings)


def test_enkelhak_adds_inhak_on_the_inner_side():
    lay = compute_layout(rectangle(4000, 3000),
                         LogParams(diameter=D, course_height=235, log_count=3))
    plan = N.plan_notches(lay, N.NOTCH_ENKELHAK)
    haks = [r for r in plan.all_removals if isinstance(r, N.TopHak)]
    main = [r for r in haks if r.u1 - r.u0 > 200]
    inhak = [r for r in haks if r.u1 - r.u0 <= 200]
    assert len(main) == len(inhak) == 4 * (2 * 3 - 1)
    hexagon = N.neck_hexagon(D, 235)
    for r in inhak:
        m = next(x for x in main if x.upper == r.upper and x.corner == r.corner)
        assert r.z_m == pytest.approx(m.z_m - 235 / 8)
        # inner side: away from the upper log's end at this corner
        up = lay.walls[r.upper[0]].logs[r.upper[1]]
        c = lay.corners[r.corner]
        uc = N._axis_param(up, c.point)
        end_is_far = up.end_corner == c.index
        mid = 0.5 * (r.u0 + r.u1)
        assert (mid < uc) == end_is_far
        # band edge B/4 from the corner point
        edge = r.u1 if end_is_far else r.u0
        assert abs(edge - uc) == pytest.approx(hexagon.mid_w / 4)


def test_enkelhak_gap_narrows_the_tool_band():
    lay = compute_layout(rectangle(4000, 3000),
                         LogParams(diameter=D, course_height=235, log_count=2))
    plan = N.plan_notches(lay, N.NOTCH_ENKELHAK, notch_gap=10)
    inhak = [r for r in plan.all_removals if isinstance(r, N.TopHak) and r.u_tool]
    assert inhak
    for r in inhak:
        assert (r.u_tool[1] - r.u_tool[0]) == pytest.approx((r.u1 - r.u0) - 10)
        assert r.tool_floor - r.z_m == pytest.approx(10)
