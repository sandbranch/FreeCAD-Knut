"""Log list (cut list): pure Python, no FreeCAD import.

One row per log (and per purlin) with what a builder needs to order and
mark the stock: wall, course, kind, profile, diameter, the joint at each
end, the lateral groove, notches along the log (T-junctions, purlins) and
openings sawn through it. Lengths and volumes come in two flavours:

* ``axis_length`` / ``raw_volume`` (here): the log's axis between its ends,
  projections included, times the profile section; for a gable log that is
  the full wall length before the roof cut.
* ``stock_length`` / ``net_volume`` (FreeCAD layer, ``features.log_list``):
  measured on the finished solids, so gable logs come out shorter and the
  notches, grooves and openings are taken off the volume.
"""

from __future__ import annotations

import csv
import io
import math
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional

from .layout import Layout, Log, Section
from .notches import BoxCut, NotchPlan, key

NOTCH_NAMES = {
    "none": "none",
    "saddle": "saddle notch",
    "nordic": "Nordic knut",
    "enkelhak": "enkelhaksknut",
    "dovetail": "dovetail",
    "half_dovetail": "half dovetail",
}
PROFILE_NAMES = {"round": "round", "dlog": "D-log", "two_sided": "round on two sides",
                 "square": "square / hewn"}


def section_area(sec: Section, steps: int = 4000) -> float:
    """Area of a profile section (circle clipped by a box), mm^2.

    Integrated over the angle (``v = R sin t``) for sections with a circle,
    which removes the square-root ends that make plain Simpson slow.
    """
    lo, hi = -sec.below, sec.above
    if hi <= lo:
        return 0.0
    if sec.radius is None:
        return (hi - lo) * (sec.left + sec.right) - sec.taper * (hi * hi - lo * lo)
    R = sec.radius
    t0 = math.asin(max(-1.0, min(1.0, lo / R)))
    t1 = math.asin(max(-1.0, min(1.0, hi / R)))
    h = (t1 - t0) / steps
    total = 0.0
    for i in range(steps + 1):
        t = t0 + i * h
        left, right = sec.lateral_at(R * math.sin(t))
        f = (left + right) * R * math.cos(t)
        total += f * (1 if i in (0, steps) else (4 if i % 2 else 2))
    return total * h / 3.0


@dataclass
class LogRow:
    wall: int  # -1 for purlins
    course: int
    kind: str  # "log", "half log", "sill", "half sill", "gable log", "purlin"
    profile: str
    diameter: Optional[float]  # None for members (sawn, see ``profile``)
    width: float
    height: float
    axis_length: float
    start_joint: str
    end_joint: str
    groove: str
    mid_notches: int
    openings: int
    raw_volume: float
    #: Filled by the FreeCAD layer from the finished solids.
    stock_length: Optional[float] = None
    net_volume: Optional[float] = None
    pieces: Optional[int] = None
    #: Members (joists, beams, rafters, boards, bucks): their mark.
    mark: str = ""

    @property
    def label(self) -> str:
        if self.mark:
            return self.mark
        if self.wall < 0:
            return f"P{self.course + 1}"
        return f"W{self.wall}-{self.course + 1:02d}"

    @property
    def is_member(self) -> bool:
        return self.wall == MEMBER_WALL


def _end_joint(layout: Layout, log: Log, corner_id: Optional[int], tee_joint: str) -> str:
    if corner_id is None:
        return "free end"
    c = layout.corners[corner_id]
    name = NOTCH_NAMES.get(c.notch, c.notch)
    if c.kind == "tee":
        return f"T-junction {tee_joint} ({name})"
    return name


def log_rows(layout: Layout, plan: NotchPlan) -> List[LogRow]:
    """One row per wall log and purlin, in wall/course order."""
    rows: List[LogRow] = []
    tee = layout.params.tee_joint
    for wall in layout.walls:
        for lg in wall.logs:
            k = key(lg)
            cuts = plan.cuts.get(k, [])
            grooved = any(c.kind == "groove" for c in cuts)
            if grooved:
                groove = "scribed"
            elif lg.section.kind == "square":
                groove = "flat (none)"
            else:
                groove = "none"
            # Notches away from the log's own ends: T-junction hosts and purlins.
            ends = {lg.start_corner, lg.end_corner}
            mids = {(c.corner, c.lower) for c in cuts
                    if c.kind not in ("groove", "purlin") and c.corner not in ends}
            mids |= {(c.corner, c.upper) for cs in plan.cuts.values() for c in cs
                     if c.lower == k and c.kind != "groove" and c.corner is not None
                     and c.corner not in ends}
            mids_n = len({m[0] for m in mids})
            mids_n += len({c.lower for c in cuts if c.kind == "purlin"})
            ops = sum(1 for r in plan.removals.get(k, [])
                      if isinstance(r, BoxCut) and r.what == "opening")
            if lg.sill:
                kind = "half sill" if lg.is_half else "sill"
            else:
                kind = "gable log" if lg.gable else ("half log" if lg.is_half else "log")
            area = section_area(lg.section)
            if lg.bottom_cut_z is not None:
                # half log: the part of the section above the cut
                cut = Section(lg.section.kind, lg.section.radius, lg.section.left,
                              lg.section.right, lg.section.top, lg.z - lg.bottom_cut_z,
                              lg.section.taper)
                area = section_area(cut)
            rows.append(LogRow(
                wall.index, lg.course, kind, PROFILE_NAMES.get(lg.section.kind, lg.section.kind),
                lg.diameter, lg.section.width, lg.top - lg.bottom, lg.length,
                _end_joint(layout, lg, lg.start_corner, tee),
                _end_joint(layout, lg, lg.end_corner, tee),
                groove, mids_n, ops, area * lg.length))
    for pu in layout.purlins:
        rows.append(LogRow(-1, pu.course, "purlin", "round", pu.diameter, pu.diameter,
                           pu.diameter, pu.length, "free end", "free end", "none",
                           0, 0, section_area(pu.section) * pu.length))
    return rows


#: ``LogRow.wall`` of members (joists, beams, rafters, boards, bucks).
MEMBER_WALL = -2
#: Marks of member rows by kind.
MEMBER_MARKS = {"joist": "J", "ceiling beam": "B", "rafter": "R", "board": "T", "buck": "K",
                "floor board": "F", "ceiling board": "C", "ridge board": "N"}


def _poly_area(poly) -> float:
    a = 0.0
    for i in range(len(poly)):
        x0, y0 = poly[i - 1]
        x1, y1 = poly[i]
        a += x0 * y1 - x1 * y0
    return abs(a) / 2.0


def member_rows(layout: Layout, openings=()) -> List[LogRow]:
    """One row per sawn member: floor joists, ceiling beams, rafters, roof
    boards and opening bucks (foundation blocks are not timber and are left
    out). Members are never cut, so stock = length and net = raw volume."""
    from .notches import opening_bucks

    ms = list(layout.members) + (list(layout.roof.deck) if layout.roof is not None else [])
    items = []
    for m in ms:
        if m.kind not in MEMBER_MARKS or m.dims is None:
            continue
        L, w, h = m.dims
        items.append((m.kind, L, w, h, m.volume, m.joint or "", m.label))
    for op in openings:
        for poly, z0, z1 in opening_bucks(layout, op):
            wall = layout.walls[op.wall]
            W = 2 * wall.logs[0].half_width if wall.logs else 0.0
            items.append(("buck", z1 - z0, W, op.buck, _poly_area(poly) * (z1 - z0),
                          "in the jamb slot" if op.slot_width > 0 and op.slot_depth > 0
                          else "lines the jamb", op.name))
    rows: List[LogRow] = []
    count: Dict[str, int] = {}
    for kind, L, w, h, vol, joint, label in items:
        n = count.get(kind, 0)
        count[kind] = n + 1
        rows.append(LogRow(MEMBER_WALL, n, kind, f"sawn {w:.0f} x {h:.0f}", None, w, h, L,
                           joint, joint, "none", 0, 0, vol, stock_length=L, net_volume=vol,
                           pieces=1, mark=f"{MEMBER_MARKS[kind]}{n + 1}"))
    return rows


@dataclass
class MemberTotal:
    kind: str
    width: float
    height: float
    count: int = 0
    length: float = 0.0
    volume: float = 0.0


def member_totals(rows: List[LogRow]) -> List[MemberTotal]:
    """Count, length and volume per member kind and section."""
    by: Dict[tuple, MemberTotal] = {}
    for r in rows:
        if not r.is_member:
            continue
        k = (r.kind, round(r.width, 1), round(r.height, 1))
        t = by.setdefault(k, MemberTotal(*k))
        t.count += 1
        t.length += r.axis_length
        t.volume += r.raw_volume
    return [by[k] for k in sorted(by)]


@dataclass
class Total:
    diameter: float
    count: int = 0
    length: float = 0.0  # stock length when known, else axis length (mm)
    volume: float = 0.0  # net volume when known, else raw (mm^3)
    raw_volume: float = 0.0


def totals(rows: List[LogRow]) -> List[Total]:
    """Count, length and volume per diameter (purlins under their own)."""
    by: Dict[float, Total] = {}
    for r in rows:
        if r.is_member:
            continue
        t = by.setdefault(round(r.diameter, 3), Total(round(r.diameter, 3)))
        t.count += 1
        t.length += r.stock_length if r.stock_length is not None else r.axis_length
        t.volume += r.net_volume if r.net_volume is not None else r.raw_volume
        t.raw_volume += r.raw_volume
    return [by[d] for d in sorted(by)]


COLUMNS = ["label", "wall", "course", "kind", "profile", "diameter", "width", "height",
           "axis_length", "stock_length", "start_joint", "end_joint", "groove",
           "mid_notches", "openings", "pieces", "raw_volume_m3", "net_volume_m3"]


def table(rows: List[LogRow]) -> List[list]:
    """Header plus one list per row; lengths in mm, volumes in m^3."""
    out = [list(COLUMNS)]
    for r in rows:
        d = asdict(r)
        out.append([
            r.label, r.wall if r.wall >= 0 else ("member" if r.is_member else "purlin"),
            r.course + 1, r.kind, r.profile,
            "" if r.diameter is None else round(r.diameter, 1), round(r.width, 1),
            round(r.height, 1),
            round(r.axis_length, 1),
            "" if r.stock_length is None else round(r.stock_length, 1),
            r.start_joint, r.end_joint, r.groove, r.mid_notches, r.openings,
            "" if d["pieces"] is None else d["pieces"],
            round(r.raw_volume / 1e9, 4),
            "" if r.net_volume is None else round(r.net_volume / 1e9, 4),
        ])
    return out


def to_csv(rows: List[LogRow]) -> str:
    buf = io.StringIO()
    w = csv.writer(buf)
    for line in table(rows):
        w.writerow(line)
    w.writerow([])
    w.writerow(["diameter", "count", "total_length_m", "total_volume_m3", "raw_volume_m3"])
    for t in totals(rows):
        w.writerow([t.diameter, t.count, round(t.length / 1000, 3), round(t.volume / 1e9, 4),
                    round(t.raw_volume / 1e9, 4)])
    mt = member_totals(rows)
    if mt:
        w.writerow([])
        w.writerow(MEMBER_TOTAL_COLUMNS)
        for line in member_total_lines(mt):
            w.writerow(line)
    return buf.getvalue()


MEMBER_TOTAL_COLUMNS = ["member", "width", "height", "count", "total_length_m",
                        "total_volume_m3"]


def member_total_lines(mt: List[MemberTotal]) -> List[list]:
    return [[t.kind, round(t.width, 1), round(t.height, 1), t.count,
             round(t.length / 1000, 3), round(t.volume / 1e9, 4)] for t in mt]
