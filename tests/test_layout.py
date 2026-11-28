"""Tests for the pure Python layout core (no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut.layout import (  # noqa: E402
    DEFAULT_COURSE_HEIGHT,
    DEFAULT_PROJECTION_FACTOR,
    ILBA_MIN_EXTENSION,
    PROJECTION_FACTOR,
    PROJECTION_FIXED,
    LayoutError,
    LogParams,
    clean_plan,
    compute_layout,
    log_count_for_height,
    rectangle,
)

D, H = 250.0, 220.0


def rect_layout(**kw):
    p = LogParams(diameter=D, course_height=H, **kw)
    return compute_layout(rectangle(6000, 4000), p, closed=True)


def test_rectangle_walls_and_corners():
    lay = rect_layout(log_count=10)
    assert len(lay.walls) == 4
    assert len(lay.corners) == 4
    assert [round(w.axis_length) for w in lay.walls] == [6000, 4000, 6000, 4000]
    assert all(abs(abs(c.angle_deg) - 90) < 1e-9 for c in lay.corners)
    assert lay.warnings == []


def test_course_count_from_log_count():
    lay = rect_layout(log_count=10)
    assert lay.log_count == 10
    assert all(len(w.logs) == 10 for w in lay.walls)
    assert len(lay.logs) == 40


def test_elevations_alternate_with_half_log_start():
    lay = rect_layout(log_count=5, half_log_first=False)
    full, half = lay.walls[0], lay.walls[1]
    assert not full.half_log_start and half.half_log_start
    assert lay.walls[2].half_log_start is False and lay.walls[3].half_log_start is True
    # Whole-log walls: axis at D/2 + k*H, nothing cut.
    for k, log in enumerate(full.logs):
        assert log.z == pytest.approx(D / 2 + k * H)
        assert log.bottom_cut_z is None
    # Half-log walls sit half a course lower, first log cut flat at the base.
    for k, log in enumerate(half.logs):
        assert log.z == pytest.approx(D / 2 + (k - 0.5) * H)
    assert half.logs[0].bottom_cut_z == pytest.approx(0.0)
    assert half.logs[0].bottom == pytest.approx(0.0)
    assert all(log.bottom_cut_z is None for log in half.logs[1:])
    # Every wall bottom is on the base plane.
    assert all(w.bottom == pytest.approx(0.0) for w in lay.walls)
    # Crossing logs at each corner are half a course apart.
    for c in lay.corners:
        zin = [lg.z for lg in lay.walls[c.wall_in].logs]
        zout = [lg.z for lg in lay.walls[c.wall_out].logs]
        assert abs(zin[0] - zout[0]) == pytest.approx(H / 2)


def test_half_log_first_flips_parity():
    lay = rect_layout(log_count=3, half_log_first=True)
    assert [w.half_log_start for w in lay.walls] == [True, False, True, False]


def test_explicit_half_log_walls_and_conflict_warning():
    lay = rect_layout(log_count=3, half_log_walls=[0, 1])
    assert [w.half_log_start for w in lay.walls] == [True, True, False, False]
    # walls 0/1 and 2/3 meet with the same parity
    assert len(lay.warnings) == 2


def test_odd_closed_plan_warns():
    tri = [(0, 0), (5000, 0), (0, 4000)]
    lay = compute_layout(tri, LogParams(diameter=D, course_height=H, log_count=3))
    assert len(lay.warnings) == 1


def test_total_height():
    n = 12
    lay = rect_layout(log_count=n)
    assert lay.height == pytest.approx(D + (n - 1) * H)
    # Half-log walls end half a course lower.
    assert lay.walls[1].top == pytest.approx(D + (n - 1) * H - H / 2)


def test_log_count_from_wall_height():
    p = LogParams(diameter=D, course_height=H, wall_height=2700)
    n = log_count_for_height(p)
    assert D + (n - 1) * H <= 2700 < D + n * H
    lay = rect_layout(wall_height=2700)
    assert lay.log_count == n
    assert lay.height <= 2700
    # Exact fit counts
    exact = D + 9 * H
    assert log_count_for_height(LogParams(diameter=D, course_height=H, wall_height=exact)) == 10
    with pytest.raises(LayoutError):
        log_count_for_height(LogParams(diameter=D, course_height=H, wall_height=100))


def test_default_projection_is_ilba_minimum():
    # ILBA 2.E.2: 230 mm past the notch edge, which is D/2 from the axis
    # crossing at a right angle.
    lay = rect_layout(log_count=2)
    assert all(w.projection_start == pytest.approx(D / 2 + ILBA_MIN_EXTENSION)
               for w in lay.walls)
    assert LogParams().effective_projection == pytest.approx(355.0)


def test_ilba_projection_follows_corner_angle():
    a, b = 6000.0, 4000.0
    pts = [(0, 0), (a, 0), (a + b * 0.5, b * math.sqrt(3) / 2), (b * 0.5, b * math.sqrt(3) / 2)]
    lay = compute_layout(pts, LogParams(diameter=D, course_height=H, log_count=1))
    # 60 and 120 degree corners: the footprint reaches R sqrt(3) along the axis
    for w in lay.walls:
        assert w.projection_start == pytest.approx(D / 2 * math.sqrt(3) + 230)
        assert w.projection_end == pytest.approx(D / 2 * math.sqrt(3) + 230)


def test_default_course_height_is_ilba_compliant():
    assert DEFAULT_COURSE_HEIGHT == 235.0 and LogParams().course_height == 235.0
    w = math.sqrt(D * D - DEFAULT_COURSE_HEIGHT ** 2)
    assert 63 <= w <= 3 / 8 * D
    assert D - DEFAULT_COURSE_HEIGHT <= D / 4
    assert DEFAULT_COURSE_HEIGHT / 2 >= D / 3


def test_projection_mode_factor_and_fixed():
    lay = rect_layout(log_count=1, projection_mode=PROJECTION_FACTOR)
    assert lay.walls[0].projection_start == pytest.approx(DEFAULT_PROJECTION_FACTOR * D)
    with pytest.raises(LayoutError):
        rect_layout(log_count=1, projection_mode=PROJECTION_FIXED)
    with pytest.raises(LayoutError):
        rect_layout(log_count=1, projection_mode="sideways")


def test_factor_projection_extends_past_corners():
    lay = rect_layout(log_count=2, projection_mode=PROJECTION_FACTOR)
    proj = DEFAULT_PROJECTION_FACTOR * D
    w0 = lay.walls[0]
    log = w0.logs[0]
    assert log.start[:2] == pytest.approx((-proj, 0.0))
    assert log.end[:2] == pytest.approx((6000 + proj, 0.0))
    assert log.length == pytest.approx(6000 + 2 * proj)
    w1 = lay.walls[1].logs[0]
    assert w1.start[:2] == pytest.approx((6000.0, -proj))
    assert w1.end[:2] == pytest.approx((6000.0, 4000 + proj))
    assert log.start_corner == 0 and log.end_corner == 1


def test_custom_projection():
    lay = rect_layout(log_count=1, projection=500)
    assert lay.walls[0].logs[0].length == pytest.approx(7000)


def test_open_plan_free_ends_have_no_projection():
    pts = [(0, 0), (6000, 0), (6000, 4000)]
    lay = compute_layout(pts, LogParams(diameter=D, course_height=H, log_count=2), closed=False)
    assert len(lay.walls) == 2 and len(lay.corners) == 1
    a, b = lay.walls
    assert a.projection_start == 0 and a.projection_end == pytest.approx(D / 2 + 230)
    assert b.projection_start == pytest.approx(D / 2 + 230) and b.projection_end == 0
    assert a.logs[0].start_corner is None and a.logs[0].end_corner == 0


def test_clean_plan_drops_duplicates_and_collinear():
    pts = [(0, 0), (3000, 0), (6000, 0), (6000, 0), (6000, 4000), (0, 4000), (0, 0)]
    assert clean_plan(pts, closed=True) == [(0, 0), (6000, 0), (6000, 4000), (0, 4000)]
    lay = compute_layout(pts, LogParams(diameter=D, course_height=H, log_count=1))
    assert len(lay.walls) == 4


def test_bad_input():
    with pytest.raises(LayoutError):
        compute_layout([(0, 0), (1, 0)], LogParams(), closed=True)
    with pytest.raises(LayoutError):
        compute_layout(rectangle(1, 1), LogParams(diameter=0))
    with pytest.raises(LayoutError):
        compute_layout(rectangle(1, 1), LogParams(log_count=0))


def test_course_height_above_diameter_warns():
    lay = compute_layout(rectangle(6000, 4000), LogParams(diameter=200, course_height=250, log_count=2))
    assert any("exceeds" in w for w in lay.warnings)


def test_layout_core_does_not_import_freecad():
    import freecad.knut.layout as m

    src = open(m.__file__).read()
    assert "import FreeCAD" not in src and "import Part" not in src
    assert math.isfinite(rect_layout(log_count=1).height)
