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
        return (hi - lo) * sec.width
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
    kind: str  # "log", "half log", "gable log", "purlin"
    profile: str
    diameter: float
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

    @property
    def label(self) -> str:
        if self.wall < 0:
            return f"P{self.course + 1}"
        return f"W{self.wall}-{self.course + 1:02d}"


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
            kind = "gable log" if lg.gable else ("half log" if lg.is_half else "log")
            area = section_area(lg.section)
            if lg.bottom_cut_z is not None:
                # half log: the part of the section above the cut
                cut = Section(lg.section.kind, lg.section.radius, lg.section.left,
                              lg.section.right, lg.section.top, lg.z - lg.bottom_cut_z)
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
            r.label, r.wall if r.wall >= 0 else "purlin", r.course + 1, r.kind, r.profile,
            round(r.diameter, 1), round(r.width, 1), round(r.height, 1),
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
    return buf.getvalue()
