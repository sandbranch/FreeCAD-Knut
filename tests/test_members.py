"""Floor joists, ceiling beams and foundation (no FreeCAD needed)."""

import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import members as M  # noqa: E402
from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0


def house(**kw):
    p = dict(log_count=8)
    p.update(kw)
    return compute_layout(rectangle(6000, 4000), LogParams(**p))


def test_floor_joists_in_the_seam_above_the_sill():
    lt = house(beam_walls=(0, 2), floor_joists=True)
    js = [m for m in lt.members if m.kind == "joist"]
    # 6000 - 250 clear / 800 -> 7 joists, evenly spaced, none at the corners
    assert len(js) == 7
    w0 = lt.walls[0]
    seam = (w0.logs[0].z + w0.logs[1].z) / 2
    for m in js:
        z0, z1 = m.z_range
        assert (z0 + z1) / 2 == pytest.approx(seam) and z1 - z0 == pytest.approx(200)
        # through: from wall 0's outer face to wall 2's outer face
        ys = [p[1] for p in m.points]
        assert min(ys) == pytest.approx(-D / 2) and max(ys) == pytest.approx(4000 + D / 2)
    xs = sorted(m.face[0][0] + 75 for m in js)
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    assert gaps == pytest.approx([5750 / 7] * 6)
    plan = N.plan_notches(lt)
    cut = {k for k, rs in plan.removals.items() for r in rs if isinstance(r, N.MemberCut)}
    # the sill and course 1 of both bearing walls lose the joist shape
    assert cut == {(0, 0), (0, 1), (2, 0), (2, 1)}
    assert not any("not a bearing wall" in w for w in lt.warnings + plan.warnings)


def test_joists_housed_to_the_axis():
    lt = house(beam_walls=(0, 2), floor_joists=True, joist_ends="axis")
    for m in lt.members:
        ys = [p[1] for p in m.points]
        assert min(ys) == pytest.approx(0) and max(ys) == pytest.approx(4000)


def test_ceiling_beams_under_the_top_log():
    lt = house(beam_walls=(0, 2), ceiling_beams=True, ceiling_spacing=1200)
    cs = [m for m in lt.members if m.kind == "ceiling beam"]
    assert len(cs) == 5
    w0 = lt.walls[0]
    seam = (w0.logs[-2].z + w0.logs[-1].z) / 2
    assert all(sum(m.z_range) / 2 == pytest.approx(seam) for m in cs)
    plan = N.plan_notches(lt)
    cut = {k for k, rs in plan.removals.items() for r in rs if isinstance(r, N.MemberCut)}
    assert cut == {(0, 6), (0, 7), (2, 6), (2, 7)}


def test_beams_need_two_parallel_walls():
    lt = house(beam_walls=(0, 1), floor_joists=True)
    assert not lt.members and any("not parallel" in w for w in lt.warnings)
    lt = house(beam_walls=(0,), floor_joists=True)
    assert not lt.members and any("two bearing walls" in w for w in lt.warnings)


def test_joists_through_an_interior_wall_warn():
    lt = compute_layout(rectangle(6000, 4000),
                        LogParams(log_count=8, beam_walls=(0, 2), floor_joists=True),
                        extra_walls=[((0, 2000), (6000, 2000))])
    plan = N.plan_notches(lt)
    assert any("not a bearing wall" in w for w in plan.warnings)


def test_foundation_wall_ring_does_not_overlap():
    lt = house(foundation="wall")
    fs = lt.members
    assert len(fs) == 4
    for i in range(4):
        for j in range(i + 1, 4):
            assert not M.polygons_overlap(fs[i].footprint, fs[j].footprint, tol=1e-6)
    # outer edge 30 mm inside the sill's outer face, inner under the inner face
    xs = [p[0] for m in fs for p in m.points]
    ys = [p[1] for m in fs for p in m.points]
    assert min(xs) == pytest.approx(-D / 2 + 30) and max(xs) == pytest.approx(6000 + D / 2 - 30)
    assert min(ys) == pytest.approx(-D / 2 + 30)
    z0, z1 = fs[0].z_range
    assert z1 == pytest.approx(0) and z0 == pytest.approx(-300)
    # the logs sit on it, nothing cut
    plan = N.plan_notches(lt)
    assert not any(isinstance(r, N.MemberCut) for r in plan.all_removals)


def test_corner_stones():
    lt = house(foundation="stones")
    assert len(lt.members) == 4 and all(m.kind == "foundation" for m in lt.members)


def test_convex_overlap_basics():
    a = M.box_member("x", (0, 0), (1, 0), 100, 20, 0, 20)
    b = M.box_member("x", (50, 0), (0, 1), 100, 20, 10, 30)
    c = M.box_member("x", (50, 0), (0, 1), 100, 20, 20, 40)
    assert M.convex_overlap(a.points, M.member_edges(a), b.points, M.member_edges(b))
    assert not M.convex_overlap(a.points, M.member_edges(a), c.points, M.member_edges(c))


# -- floor and ceiling boards, bays split by interior walls -----------------


def test_floor_boards_on_the_joists():
    lt = house(beam_walls=(0, 2), floor_joists=True, floor_boards=True)
    js = [m for m in lt.members if m.kind == "joist"]
    bs = [m for m in lt.members if m.kind == "floor board"]
    top = max(m.z_range[1] for m in js)
    assert bs and all(m.z_range == pytest.approx((top, top + 35)) for m in bs)
    # across the joists (along wall 0, x), between the inner faces
    ys = sorted(y for m in bs for y in (p[1] for p in m.points))
    assert ys[0] == pytest.approx(D / 2) and ys[-1] == pytest.approx(4000 - D / 2)
    widths = {round(m.dims[1], 6) for m in bs}
    assert len(widths) == 1 and max(widths) <= 150
    xs = [x for m in bs for x in (p[0] for p in m.points)]
    assert min(xs) == pytest.approx(D / 2) and max(xs) == pytest.approx(6000 - D / 2)
    # they touch no log: no member cut beyond the joists' own
    plan = N.plan_notches(lt)
    cut = {k for k, rs in plan.removals.items() for r in rs if isinstance(r, N.MemberCut)}
    assert cut == {(0, 0), (0, 1), (2, 0), (2, 1)}
    area = sum(m.volume for m in bs) / 35
    assert area == pytest.approx((6000 - D) * (4000 - D))


def test_ceiling_boards_on_the_beams():
    lt = house(beam_walls=(0, 2), ceiling_beams=True, ceiling_boards=True)
    cs = [m for m in lt.members if m.kind == "ceiling beam"]
    bs = [m for m in lt.members if m.kind == "ceiling board"]
    assert bs and min(m.z_range[0] for m in bs) == pytest.approx(max(m.z_range[1] for m in cs))


def test_interior_wall_parallel_to_joists_splits_the_bays():
    extra = [((2500.0, 0.0), (2500.0, 4000.0))]
    p = dict(log_count=8, beam_walls=(0, 2), floor_joists=True, floor_boards=True)
    old = compute_layout(rectangle(6000, 4000), LogParams(**p), extra_walls=extra)
    new = compute_layout(rectangle(6000, 4000), LogParams(split_at_interior=True, **p),
                         extra_walls=extra)
    hw = D / 2
    for lt, split in ((old, False), (new, True)):
        plan = N.plan_notches(lt)
        cut = {k[0] for k, rs in plan.removals.items() for r in rs
               if isinstance(r, N.MemberCut)}
        if split:
            assert 4 not in cut  # the interior wall keeps its logs whole
            for m in lt.members:
                xs = [q[0] for q in m.points]
                assert max(xs) <= 2500 - hw + 1e-6 or min(xs) >= 2500 + hw - 1e-6
            js = [m for m in lt.members if m.kind == "joist"]
            left = [m for m in js if m.points[0][0] < 2500]
            # bays 125..2375 (2250 / 800 -> 3) and 2625..5875 (3250 / 800 -> 4)
            assert len(left) == 3 and len(js) == 7
        bs = [m for m in lt.members if m.kind == "floor board"]
        area = sum(m.volume for m in bs) / 35
        want = (6000 - D - (2 * hw if split else 0)) * (4000 - D)
        assert area == pytest.approx(want)


def test_split_ignores_interior_walls_across_the_joists():
    extra = [((0.0, 2000.0), (6000.0, 2000.0))]
    p = dict(log_count=8, beam_walls=(0, 2), floor_joists=True)
    a = compute_layout(rectangle(6000, 4000), LogParams(**p), extra_walls=extra)
    b = compute_layout(rectangle(6000, 4000), LogParams(split_at_interior=True, **p),
                       extra_walls=extra)
    assert [m.face for m in a.members] == [m.face for m in b.members]
