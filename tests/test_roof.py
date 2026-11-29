"""Gable ends and purlins (no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut import roof as R  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0


def house(**kw):
    p = dict(log_count=8, gable_walls=(1, 3))
    p.update(kw)
    return compute_layout(rectangle(6000, 4000), LogParams(**p))


def test_no_gables_no_roof():
    lt = compute_layout(rectangle(6000, 4000), LogParams(log_count=8))
    assert lt.roof is None and lt.purlins == []


def test_planes_rise_from_the_eaves_tops():
    lt = house()
    r = lt.roof
    assert r.gable_walls == [1, 3] and r.eaves_walls == [0, 2]
    top = lt.walls[0].top
    assert top == pytest.approx(D + 7 * H)  # eaves walls start whole
    for p in r.planes:
        assert p.z0 == pytest.approx(top)
        assert p.slope == pytest.approx(math.tan(math.radians(27)))
    assert r.span == pytest.approx(4000)
    assert r.ridge_z == pytest.approx(top + math.tan(math.radians(27)) * 2000)
    assert lt.warnings == []


def test_gable_courses_until_the_residue_runs_out():
    lt = house()
    g = lt.walls[1]
    extra = [lg for lg in g.logs if lg.gable]
    assert [lg.course for lg in extra] == list(range(8, 8 + len(extra)))
    r = lt.roof
    # last built course keeps at least the minimum residue, the next would not
    assert r.ridge_z - extra[-1].bottom >= R.MIN_GABLE_RESIDUE
    assert r.ridge_z - (extra[-1].bottom + H) < R.MIN_GABLE_RESIDUE
    # eaves walls get no gable courses; height reports the eaves
    assert not any(lg.gable for lg in lt.walls[0].logs)
    assert lt.top == pytest.approx(lt.walls[0].top)


def test_roof_cuts_on_gable_logs_only():
    lt = house()
    plan = N.plan_notches(lt)
    cut = {k for k, rs in plan.removals.items() if any(isinstance(x, N.RoofCut) for x in rs)}
    assert cut and all(k[0] in (1, 3) for k in cut)
    # every gable course is cut, the low courses are not
    assert all((1, lg.course) in cut for lg in lt.walls[1].logs if lg.gable)
    assert (1, 0) not in cut


def test_purlins_touch_the_roof_planes():
    lt = house(purlin_count=1, purlin_diameter=220, purlin_courses=0)
    r = lt.roof
    assert len(r.purlins) == 3
    cos_p = math.cos(math.radians(27))
    for pu in r.purlins:
        x, y = pu.start[0], pu.start[1]
        roof_z = min(p.z_at(x, y) for p in r.planes)
        # the plane is tangent to the purlin: axis Rp / cos(pitch) below it
        assert roof_z - pu.z == pytest.approx(110 / cos_p)
    ys = sorted(pu.start[1] for pu in r.purlins)
    assert ys == pytest.approx([1000, 2000, 3000])
    # gable overhang past the gable faces at both ends
    xs = sorted((pu.start[0], pu.end[0]) for pu in r.purlins)[0]
    assert xs[0] == pytest.approx(-(D / 2 + 500)) and xs[1] == pytest.approx(6000 + D / 2 + 500)


def test_purlin_cuts_go_into_gable_logs():
    lt = house()
    plan = N.plan_notches(lt)
    pc = [c for c in plan.all_cuts if c.kind == "purlin"]
    assert pc and all(c.lower[0] == R.PURLIN_WALL and c.upper[0] in (1, 3) for c in pc)
    # purlins are never cut themselves
    assert not any(c.upper[0] == R.PURLIN_WALL for c in plan.all_cuts)


def test_no_ridge_purlin_and_more_side_purlins():
    lt = house(purlin_count=2, ridge_purlin=False, purlin_courses=0)
    assert len(lt.roof.purlins) == 4


def test_bad_gable_choice_warns():
    lt = house(gable_walls=(0, 1))
    assert any("also a gable" in w for w in lt.warnings)
    lt = house(gable_walls=(7,))
    assert any("not outer walls" in w for w in lt.warnings) and lt.roof is None


def test_single_gable_cuts_but_builds_no_purlins():
    lt = house(gable_walls=(1,))
    assert lt.roof is not None and lt.roof.purlins == []
    assert any("two gable walls" in w for w in lt.warnings)


def test_steep_low_purlin_over_an_interior_wall_warns():
    p = LogParams(log_count=8, gable_walls=(1, 3), purlin_count=3, roof_pitch=10,
                  purlin_courses=0)
    lt = compute_layout(rectangle(6000, 4000), p, extra_walls=[((0, 1000), (6000, 1000))])
    assert any("overlap" in w for w in lt.warnings)


def test_side_purlins_in_course_seams_every_second_course():
    lt = house()
    r = lt.roof
    g = lt.walls[1].logs
    seams = sorted({(g[k].z + g[k + 1].z) / 2 for k in range(len(g) - 1)})
    side = [pu for pu, lab in zip(r.purlins, r.purlin_labels) if lab.startswith("side")]
    assert side, r.purlin_labels
    cos_p = math.cos(math.radians(27))
    for pu in side:
        assert any(abs(pu.z - s) < 1e-6 for s in seams), pu.z
        x, y = pu.start[0], pu.start[1]
        roof_z = min(p.z_at(x, y) for p in r.planes)
        assert roof_z - pu.z == pytest.approx(R.DEFAULT_PURLIN_DIAMETER / 2 / cos_p)
    # one side purlin every second seam: consecutive side purlins on a side
    # are two courses apart
    ys = sorted({round(pu.z, 6) for pu in side})
    assert all(b - a == pytest.approx(2 * H) for a, b in zip(ys, ys[1:]))
    # symmetric about the ridge, ridge purlin included
    assert len(side) % 2 == 0 and "ridge purlin" in r.purlin_labels
    assert lt.warnings == []


def test_purlin_neck_is_an_own_removal_and_shapes_the_tool():
    lt = house()
    plan = N.plan_notches(lt)
    r = lt.roof
    assert r.neck == pytest.approx((0.5 * 220, 0.6 * 220))
    for pu in r.purlins:
        necks = [x for x in plan.removals.get(N.key(pu), []) if isinstance(x, N.Neck)]
        assert len(necks) == 2  # one through each gable
        hx = necks[0].hexagon
        assert hx.top_w == hx.mid_w == pytest.approx(110) and hx.half_h == pytest.approx(66)
        # neck span covers the gable thickness exactly
        assert necks[0].s1 - necks[0].s0 == pytest.approx(D)
    pc = [c for c in plan.all_cuts if c.kind == "purlin"]
    assert all(any(isinstance(x, N.Neck) for x in plan.tool_removals(c)) for c in pc)
    # the old joint on request
    lw = house(purlin_joint="whole")
    assert lw.roof.neck is None


def test_eaves_overhang_default_sourced():
    assert R.DEFAULT_EAVES_OVERHANG == 450.0 and LogParams().eaves_overhang == 450.0
    assert LogParams().purlin_diameter == 220.0


def test_long_purlin_span_warns():
    lt = compute_layout(rectangle(9000, 4000), LogParams(log_count=8, gable_walls=(1, 3)))
    assert any("support every 5 to 7 m" in w for w in lt.warnings)


def test_reistro_boards_on_the_planes():
    lt = house(roof_deck="boards")
    r = lt.roof
    boards = r.deck
    assert boards and all(b.kind == "board" for b in boards)
    n = len(boards) // 2
    # boards cover the roof length exactly, side by side
    total = sum(b.length for b in boards[:n])
    assert total == pytest.approx(r.ridge_range[1] - r.ridge_range[0])
    # each board's underside lies on its plane
    for b in boards:
        x, y, z = b.face[0]
        assert min(abs(p.z_at(x, y) - z) for p in r.planes) < 1e-6
    plan = N.plan_notches(lt)
    mc = [(k, x) for k, xs in plan.removals.items() for x in xs if isinstance(x, N.MemberCut)]
    # boards bite into the eaves top logs only
    assert mc and all(k[0] in (0, 2) for k, _ in mc)


def test_rafters_raise_the_planes_and_drop_the_purlins():
    base = house()
    lt = house(roof_deck="rafters", rafter_height=150, rafter_width=75, rafter_spacing=600)
    r = lt.roof
    cos_p = math.cos(math.radians(27))
    assert r.planes[0].z0 == pytest.approx(base.roof.planes[0].z0 + 150 / cos_p)
    raf = r.deck
    assert raf and all(m.kind == "rafter" for m in raf)
    for pu in r.purlins:
        x, y = pu.start[0], pu.start[1]
        roof_z = min(p.z_at(x, y) for p in r.planes)
        assert roof_z - pu.z == pytest.approx((110 + 150) / cos_p)
    # rafters stay between the gables' inner faces
    xs = [p[0] for m in raf for p in m.points]
    assert min(xs) >= D / 2 - 1e-6 and max(xs) <= 6000 - D / 2 + 1e-6
    plan = N.plan_notches(lt)
    mc = [k for k, xs in plan.removals.items() for x in xs if isinstance(x, N.MemberCut)]
    assert mc and all(k[0] in (0, 2) for k in mc)
