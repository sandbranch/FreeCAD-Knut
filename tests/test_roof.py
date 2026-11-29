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
    lt = house(purlin_count=1, purlin_diameter=220)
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
    lt = house(purlin_count=2, ridge_purlin=False)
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
    p = LogParams(log_count=8, gable_walls=(1, 3), purlin_count=3, roof_pitch=10)
    lt = compute_layout(rectangle(6000, 4000), p, extra_walls=[((0, 1000), (6000, 1000))])
    assert any("overlap" in w for w in lt.warnings)
