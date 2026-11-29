"""Chamfered purlin necks, interior gables, boards on rafters (no FreeCAD)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import notches as N  # noqa: E402
from freecad.knut import roof as R  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0
INTERIOR = [((2500.0, 0.0), (2500.0, 4000.0))]


def house(extra=(), **kw):
    p = dict(log_count=6, gable_walls=(1, 3))
    p.update(kw)
    return compute_layout(rectangle(5000, 4000), LogParams(**p), extra_walls=extra)


def test_chamfered_neck():
    lt = house(purlin_joint="chamfer")
    r = lt.roof
    Dp = 220.0
    B, H2 = r.neck
    assert B == pytest.approx(0.64 * Dp) and H2 == pytest.approx(0.8 * Dp)
    assert r.neck_top == pytest.approx(0.6 * Dp)
    plan = N.plan_notches(lt)
    for pu in r.purlins:
        necks = [x for x in plan.removals_for(pu) if isinstance(x, N.Neck)]
        assert len(necks) == 2
        hx = necks[0].hexagon
        assert (hx.top_w, hx.mid_w, hx.half_h) == pytest.approx((0.6 * Dp, B, H2 / 2))
        # top and bottom vertices on the purlin's circle (chamfer ends on the round)
        assert math.hypot(hx.top_w / 2, hx.half_h) == pytest.approx(Dp / 2)
        cut = [lg for lg in lt.walls[1].logs
               if any(c.kind == "purlin" and c.lower == N.key(pu) for c in plan.cuts_for(lg))]
        assert cut and all(lg.top > pu.z - H2 / 2 and lg.bottom < pu.z + H2 / 2 for lg in cut)
    assert not any("does not fit" in w for w in lt.warnings)


def test_chamfer_that_does_not_fit_warns():
    lt = house(purlin_joint="chamfer", purlin_neck_width=100.0)
    assert lt.roof.neck is None and any("chamfered purlin neck" in w for w in lt.warnings)


def test_interior_gable_rises_into_the_roof():
    lt = house(INTERIOR, interior_gables=True)
    r = lt.roof
    iw = lt.walls[4]
    assert r.interior_gables == [4]
    g = [lg for lg in iw.logs if lg.gable]
    assert len(g) >= 3
    plan = N.plan_notches(lt)
    for lg in g:
        rcs = [x for x in plan.removals_for(lg) if isinstance(x, N.RoofCut)]
        assert rcs
        # the planes are the eaves planes (no rafters)
        assert {round(x.z0, 6) for x in rcs} <= {round(p.z0, 6) for p in r.planes}
    for pu in r.purlins:
        necks = [x for x in plan.removals_for(pu) if isinstance(x, N.Neck)]
        assert len(necks) == 3  # two gables and the interior gable
        assert any(c.kind == "purlin" and c.lower == N.key(pu)
                   for lg in iw.logs for c in plan.cuts_for(lg))
    assert not any("underside" in w for w in lt.warnings)
    # without the option the interior wall stops at the eaves and the purlins warn
    lt2 = house(INTERIOR)
    assert not any(lg.gable for lg in lt2.walls[4].logs)


def test_interior_gable_under_rafters_stops_at_their_undersides():
    lt = house(INTERIOR, interior_gables=True, roof_deck="rafters")
    r = lt.roof
    rise = 150.0 / math.cos(math.radians(27))
    plan = N.plan_notches(lt)
    zs = {round(x.z0, 6) for lg in lt.walls[4].logs for x in plan.removals_for(lg)
          if isinstance(x, N.RoofCut)}
    assert zs == {round(p.z0 - rise, 6) for p in r.planes}
    # no rafter is let into the interior gable
    assert not any(isinstance(x, N.MemberCut) and x.member.kind == "rafter"
                   for lg in lt.walls[4].logs for x in plan.removals_for(lg))


def test_boards_on_rafters():
    lt = house(roof_deck="rafters", rafter_boards=True)
    r = lt.roof
    bs = [m for m in r.deck if m.kind == "board"]
    rs = [m for m in r.deck if m.kind == "rafter"]
    assert rs and bs
    cos_p = math.cos(math.radians(27))
    for m in bs:
        L, w, t = m.dims
        assert t == 35.0 and w <= 150.0 + 1e-9
        assert L == pytest.approx(m.length)
        assert m.extrude[2] == 0.0
        assert m.volume == pytest.approx(L * w * t)
    # boards on each side cover the run from the eaves overhang to the ridge
    for p in r.planes:
        mine = [m for m in bs if m.label.endswith(f"wall {p.eaves_wall}")]
        run = sum(m.dims[1] for m in mine) * cos_p
        w = lt.walls[p.eaves_wall]
        d_r = r.span / 2
        assert run == pytest.approx(d_r + w.logs[0].half_width + r.eaves_overhang)
        for m in mine:
            # its underside lies on the roof plane (the rafters' tops)
            A = m.face[0]
            assert A[2] == pytest.approx(p.z_at(A[0], A[1]))
    # no board is let into any log
    plan = N.plan_notches(lt)
    assert not any(isinstance(x, N.MemberCut) and x.member.kind == "board"
                   for x in plan.all_removals)


@pytest.mark.parametrize("deck,boards", [("boards", False), ("rafters", True),
                                         ("rafters", False)])
def test_ridge_boards_meet_on_the_ridge(deck, boards):
    lt = house(roof_deck=deck, rafter_boards=boards, ridge_boards=True)
    rb = [m for m in lt.roof.deck if m.kind == "ridge board"]
    assert len(rb) == 2
    r = lt.roof
    # the plumb ridge plane is y = 2000 (eaves walls 0 and 2 at y 0 and 4000)
    faces = [[q for q in m.face] for m in rb]
    for f in faces:
        ys = [q[1] for q in f]
        assert min(abs(y - 2000) for y in ys) < 1e-6
        assert all((y <= 2000 + 1e-6) for y in ys) or all((y >= 2000 - 1e-6) for y in ys)
    # the two mitre edges coincide
    ea = sorted((round(q[1], 6), round(q[2], 6)) for q in faces[0] if abs(q[1] - 2000) < 1e-6)
    eb = sorted((round(q[1], 6), round(q[2], 6)) for q in faces[1] if abs(q[1] - 2000) < 1e-6)
    assert ea == eb and len(ea) == 2
    # bottom on top of the deck: at the ridge, deck top = ridge + board (vertical)
    t = 35.0 / math.cos(math.radians(r.pitch_deg)) if deck == "boards" or boards else 0.0
    assert ea[0][1] == pytest.approx(r.ridge_z + t)
    # along the whole roof
    for m in rb:
        assert m.dims[0] == pytest.approx(r.ridge_range[1] - r.ridge_range[0])
        assert m.volume == pytest.approx(m.dims[0] * (150 * 35 + 0.5 * 35 * 35 * math.tan(
            math.radians(r.pitch_deg))), rel=1e-6)
