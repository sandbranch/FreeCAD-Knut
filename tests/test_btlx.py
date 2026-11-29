"""BTLx export (no FreeCAD needed): processings rebuilt by their readers,
NotExported lists, schema validation (downloads the schema into tests/out/;
skipped offline or without lxml)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from freecad.knut import btlx as B  # noqa: E402
from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0


def build(openings=(), notch="saddle", **kw):
    p = dict(log_count=6)
    p.update(kw)
    lt = compute_layout(rectangle(5000, 4000), LogParams(**p))
    plan = N.plan_notches(lt, notch, openings=openings)
    return lt, plan, B.export_parts(lt, plan, openings)


def lap_box(pe, prm):
    return B.lap_box_from_params(pe.part, prm["side"], prm["Orientation"], prm["StartX"],
                                 prm["StartY"], prm["Angle"], 90.0, 0.0, prm["Length"],
                                 prm["Width"], prm["Depth"],
                                 limited_front='FaceLimitedFront="yes"' in
                                 prm["MachiningLimits"])


def test_square_house_corner_laps():
    lt, plan, parts = build(profile_kind="square", profile_width=200.0)
    by = {pe.part.name: pe for pe in parts}
    w0 = lt.walls[0]
    # course 1 of wall 0 (whole start) sits over course 0/1 of the crossing walls
    for lg in w0.logs:
        pe = by[f"W0-{lg.course + 1:02d}"]
        cuts = [c for c in plan.cuts_for(lg) if c.kind == "saddle"]
        laps = [p for k, p, _l in pe.processings if k == "Lap"]
        assert len(laps) == len(cuts)
        assert not pe.skipped
        for prm in laps:
            pts = lap_box(pe, prm)
            rng = B.aabb(pts)
            # 200 wide (the crossing log), through the whole width, from the
            # bottom face H/2 up (the overlap of crossing square logs)
            assert rng[0][1] - rng[0][0] == pytest.approx(200.0)
            assert rng[2] == pytest.approx((0.0, pe.part.width))
            assert rng[1][0] == pytest.approx(0.0) and rng[1][1] == pytest.approx(H / 2)
            # centred on a corner: 355 (ILBA projection) - ... from the start
            mid = (rng[0][0] + rng[0][1]) / 2
            assert min(abs(mid - lg.length + p) for p in (w0.projection_end,)) < 1e-6 or \
                abs(mid - w0.projection_start) < 1e-6
    assert B.summary(parts)["Lap"] > 0


def test_round_house_lists_what_is_not_exported():
    lt, plan, parts = build()
    pe = [p for p in parts if p.part.name == "W0-03"][0]
    assert pe.processings == []
    text = "; ".join(pe.skipped)
    assert "round section" in text and "lateral groove (scribed)" in text
    assert "saddle notch (not mapped) x2" in text
    nordic = build(notch="nordic")[2]
    t2 = "; ".join(p for pe in nordic for p in pe.skipped)
    assert "Nordic knut neck (hexagonal)" in t2 and "corner hak on the top" in t2


def test_gable_roof_cuts_and_purlin_necks():
    lt, plan, parts = build(gable_walls=(1, 3), log_count=6)
    by = {pe.part.name: pe for pe in parts}
    gl = [lg for lg in lt.walls[1].logs if lg.gable]
    for lg in gl:
        pe = by[f"W1-{lg.course + 1:02d}"]
        jacks = [p for k, p, _l in pe.processings if k == "JackRafterCut"]
        rcs = [r for r in plan.removals_for(lg) if isinstance(r, N.RoofCut)]
        assert 1 <= len(jacks) <= len(rcs)
        for prm in jacks:
            q, n = B.jack_plane_from_params(pe.part, prm["side"], prm["Orientation"],
                                            prm["StartX"], prm["Angle"], prm["Inclination"])
            # the plane rises at the roof pitch along the log
            assert math.degrees(math.acos(abs(n.y))) == pytest.approx(27.0)  # part coords
            w = pe.part.to_world(q)
            rc = [r for r in rcs if abs(r.z_at(w.x, w.y) - w.z) < 1e-6]
            assert rc
    # purlins: four laps round each squared neck, two necks per purlin
    pur = [pe for pe in parts if pe.kind == "purlin"]
    assert pur and all(sum(1 for k, _p, _l in pe.processings if k == "Lap") == 8
                       for pe in pur)
    B2, H2 = lt.roof.neck
    pe = pur[0]
    laps = [p for k, p, _l in pe.processings if k == "Lap"]
    rem = [B.aabb(lap_box(pe, p)) for p in laps]
    # what is left at the neck: the B x H2 rectangle centred in the section
    xs = sorted({round(r[0][0], 6) for r in rem})
    x0 = xs[0]
    at = [r for r in rem if abs(r[0][0] - x0) < 1e-6]
    ys = sorted(v for r in at for v in r[1])
    zs = sorted(v for r in at for v in r[2])
    c = pe.part.height / 2
    assert any(abs(v - (c - H2 / 2)) < 1e-6 for v in ys) and \
        any(abs(v - (c + H2 / 2)) < 1e-6 for v in ys)
    assert any(abs(v - (c - B2 / 2)) < 1e-6 for v in zs)
    # gable logs: rectangular cut-outs where a purlin passes
    cut = [pe for pe in parts if any(lab == "purlin cut-out"
                                     for _k, _p, lab in pe.processings)]
    assert len(cut) >= 2 * len(pur)


def test_openings_pieces_and_laps():
    door = N.Opening(wall=0, offset=1200, width=900, sill=0, height=4 * H, slot_width=38,
                     slot_depth=100)
    win = N.Opening(wall=2, offset=1500, width=1000, sill=H / 2 + H, height=2 * H)
    lt, plan, parts = build([door, win], profile_kind="square", profile_width=200.0)
    names = [pe.part.name for pe in parts]
    # door: logs it passes split in two (a, b)
    w0 = [lg for lg in lt.walls[0].logs if lg.bottom < 4 * H - 1e-6]
    for lg in w0:
        assert f"W0-{lg.course + 1:02d}a" in names and f"W0-{lg.course + 1:02d}b" in names
        a = [pe for pe in parts if pe.part.name == f"W0-{lg.course + 1:02d}a"][0]
        slots = [p for k, p, lab in a.processings if lab == "jamb slot"]
        assert len(slots) == 1
        r = B.aabb(lap_box(a, slots[0]))
        assert r[0][1] == pytest.approx(a.part.length) and \
            r[0][1] - r[0][0] == pytest.approx(100.0)
        assert r[2][1] - r[2][0] == pytest.approx(38.0)
        assert r[1] == pytest.approx((0.0, a.part.height))
    # window sill and head on course lines here: no partial laps; whole logs between
    assert not any("not a lap" in s for pe in parts for s in pe.skipped)


def test_joists_and_rafters():
    lt, plan, parts = build(beam_walls=(0, 2), floor_joists=True, gable_walls=(1, 3),
                            roof_deck="rafters", log_count=6)
    js = [pe for pe in parts if pe.kind == "joist"]
    assert js and all(not pe.processings and not pe.skipped for pe in js)
    j = js[0]
    assert (j.part.length, j.part.height, j.part.width) == pytest.approx(
        (4000 + D, 200.0, 150.0))
    # sill and course 1 of wall 0 carry one housing lap per joist
    by = {pe.part.name: pe for pe in parts}
    for nm in ("W0-01", "W0-02"):
        n = sum(1 for _k, _p, lab in by[nm].processings if lab == "joist housing")
        assert n == len(js)
    raf = [pe for pe in parts if pe.kind == "rafter"]
    assert raf
    for pe in raf:
        jk = [p for k, p, _l in pe.processings if k == "JackRafterCut"]
        assert len(jk) == 2
        for prm in jk:
            q, n = B.jack_plane_from_params(pe.part, prm["side"], prm["Orientation"],
                                            prm["StartX"], prm["Angle"], prm["Inclination"])
            nw = pe.part.X * n.x + pe.part.Y * n.y + pe.part.Z * n.z
            assert abs(nw.z) < 1e-9  # plumb cut
        assert pe.part.height == pytest.approx(150.0) and pe.part.width == pytest.approx(75.0)
    eaves = by[f"W0-{len(lt.walls[0].logs):02d}"]
    assert any("rafter housing" in s for s in eaves.skipped)
    dv = build(beam_walls=(0, 2), floor_joists=True, joist_joint="dovetail")[2]
    assert any("dovetail ends" in s for pe in dv if pe.kind == "joist" for s in pe.skipped)
    assert any("joist housing (dovetail" in s for pe in dv for s in pe.skipped)


def test_bucks_parts():
    op = N.Opening(wall=0, offset=1200, width=900, sill=0, height=2000, buck=50)
    lt, plan, parts = build([op])
    bk = [pe for pe in parts if pe.kind == "buck"]
    assert len(bk) == 2
    assert (bk[0].part.length, bk[0].part.height, bk[0].part.width) == pytest.approx(
        (2000.0, 50.0, 250.0)) or (bk[0].part.length, bk[0].part.width,
                                    bk[0].part.height) == pytest.approx((2000.0, 50.0, 250.0))


def test_xml_validates():
    lxml = pytest.importorskip("lxml")  # noqa: F841
    from btlx_schema import validate
    door = N.Opening(wall=0, offset=1200, width=900, sill=0, height=4 * H, slot_width=38,
                     slot_depth=100, buck=50)
    lt, plan, parts = build([door], profile_kind="square", profile_width=200.0,
                            gable_walls=(1, 3), beam_walls=(0, 2), floor_joists=True,
                            roof_deck="rafters")
    text = B.to_xml("test house", parts)
    ok, errors = validate(text)
    if ok is None:
        pytest.skip("BTLx schema not reachable")
    assert ok, errors[:5]
    assert 'Name="NotExported"' in text or all(not pe.skipped for pe in parts)
    # negative control: a wrong element order is rejected
    bad = text.replace("<Orientation>", "<Xorientation>", 1).replace(
        "</Orientation>", "</Xorientation>", 1)
    ok2, _ = validate(bad)
    assert ok2 is False


def test_chamfered_purlin_notes():
    lt, plan, parts = build(gable_walls=(1, 3), purlin_joint="chamfer")
    notes = "; ".join(s for pe in parts for s in pe.skipped)
    assert "chamfered purlin neck (hexagonal)" in notes
    assert "notch for a chamfered purlin neck (not mapped)" in notes
