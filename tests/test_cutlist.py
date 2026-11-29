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
