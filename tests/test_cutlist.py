"""Log list / cut list (no FreeCAD needed)."""

import math
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from freecad.knut import cutlist as C  # noqa: E402
from freecad.knut import notches as N  # noqa: E402
from freecad.knut.layout import LogParams, Section, compute_layout, rectangle  # noqa: E402

D, H = 250.0, 235.0


def rows_for(notch="saddle", extra=(), openings=(), **kw):
    p = LogParams(log_count=4, **kw)
    lt = compute_layout(rectangle(6000, 4000), p, extra_walls=extra)
    return C.log_rows(lt, N.plan_notches(lt, notch, openings=openings)), lt


def test_section_areas():
    assert C.section_area(Section("round", 125)) == pytest.approx(math.pi * 125 ** 2, rel=1e-6)
    sq = Section("square", None, 100, 100, 117.5, 117.5)
    assert C.section_area(sq) == pytest.approx(200 * 235, rel=1e-6)
    # half disc
    assert C.section_area(Section("round", 125, bottom=0)) == pytest.approx(
        math.pi * 125 ** 2 / 2, rel=1e-5)


def test_one_row_per_log_with_joints_and_groove():
    rows, lt = rows_for()
    assert len(rows) == 16
    r0 = rows[0]
    assert (r0.wall, r0.course, r0.kind) == (0, 0, "log")
    assert r0.start_joint == r0.end_joint == "saddle notch"
    assert r0.groove == "none"  # bottom whole log sits on the sill
    assert rows[1].groove == "scribed"
    assert r0.axis_length == pytest.approx(6000 + 2 * (D / 2 + 230))
    half = [r for r in rows if r.wall == 1 and r.course == 0][0]
    assert half.kind == "half log"
    # axis H/2 above... the cut at the base is c = 7.5 below the axis
    R, c = 125.0, 125.0 - H / 2
    seg = math.pi * R * R / 2 + c * math.sqrt(R * R - c * c) + R * R * math.asin(c / R)
    assert half.raw_volume == pytest.approx(seg * half.axis_length, rel=1e-5)
    assert r0.label == "W0-01"


def test_tee_and_openings_counted():
    op = N.Opening(wall=0, offset=1000, width=900, sill=0, height=2000)
    rows, lt = rows_for(extra=[((3000, 0), (3000, 4000))], openings=[op])
    host = [r for r in rows if r.wall == 0 and r.course == 1][0]
    assert host.mid_notches == 1 and host.openings == 1
    inner = [r for r in rows if r.wall == 4][0]
    assert inner.start_joint.startswith("T-junction through")


def test_totals_by_diameter_and_csv():
    rows, lt = rows_for(gable_walls=(1, 3), purlin_diameter=220)
    kinds = {r.kind for r in rows}
    assert {"log", "half log", "gable log", "purlin"} <= kinds
    pur = [r for r in rows if r.kind == "purlin"]
    assert len(pur) == 3 and all(r.label.startswith("P") for r in pur)
    tot = C.totals(rows)
    assert [t.diameter for t in tot] == [220.0, 250.0]
    assert tot[0].count == 3
    assert sum(t.count for t in tot) == len(rows)
    assert tot[1].length == pytest.approx(sum(r.axis_length for r in rows if r.diameter == 250))
    text = C.to_csv(rows)
    lines = text.splitlines()
    assert lines[0].startswith("label,wall,course,kind")
    assert len(lines) == 1 + len(rows) + 1 + 1 + 2


def test_members_in_the_log_list():
    p = dict(log_count=6, gable_walls=(1, 3), roof_deck="rafters", beam_walls=(0, 2),
             floor_joists=True, joist_joint="dovetail", ceiling_beams=True,
             foundation="wall")
    lt = compute_layout(rectangle(6000, 4000), LogParams(**p))
    op = N.Opening(wall=0, offset=1000, width=900, sill=0, height=2000, slot_width=38,
                   slot_depth=100, buck=50)
    rows = C.log_rows(lt, N.plan_notches(lt, openings=[op])) + C.member_rows(lt, [op])
    mem = [r for r in rows if r.is_member]
    kinds = {r.kind for r in mem}
    assert kinds == {"joist", "ceiling beam", "rafter", "buck"}  # no foundation
    js = [r for r in mem if r.kind == "joist"]
    assert [r.label for r in js] == [f"J{i + 1}" for i in range(len(js))]
    j = js[0]
    assert j.width == 150 and j.height == 200 and j.start_joint == "dovetail"
    assert j.axis_length == pytest.approx(4000 + 2 * 125)
    # dovetail: four tail triangles off the box
    tail = 125.0
    assert j.raw_volume == pytest.approx((j.axis_length * 150 - 4 * 0.5 * tail * 25.4) * 200)
    raf = [r for r in mem if r.kind == "rafter"][0]
    assert raf.width == 75 and raf.height == 150
    m = [m for m in lt.roof.deck][0]
    assert raf.raw_volume == pytest.approx(m.volume)
    # rafter: length along the slope times section (a parallelogram face)
    assert raf.raw_volume == pytest.approx(raf.axis_length * 75 * 150, rel=1e-9)
    bucks = [r for r in mem if r.kind == "buck"]
    assert len(bucks) == 2 and bucks[0].axis_length == pytest.approx(2000)
    # flange 50 x 250 plus comb 38 x 100, 2000 high
    assert bucks[0].raw_volume == pytest.approx((50 * 250 + 38 * 100) * 2000)
    # log totals unchanged by members; member totals per kind and section
    assert sum(t.count for t in C.totals(rows)) == len(rows) - len(mem)
    mt = C.member_totals(rows)
    assert {(t.kind, t.width, t.height) for t in mt} >= {("joist", 150, 200),
                                                          ("rafter", 75, 150)}
    assert sum(t.count for t in mt) == len(mem)
    text = C.to_csv(rows)
    assert "member,width,height,count" in text
    line = [ln for ln in text.splitlines() if ln.startswith("J1,")][0]
    assert line.split(",")[5] == ""  # no diameter for sawn members
