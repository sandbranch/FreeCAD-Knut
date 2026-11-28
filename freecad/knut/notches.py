"""Corner notches and lateral grooves: pure Python, no FreeCAD import.

Works on a :class:`~freecad.knut.layout.Layout` and decides, for every log,
which other logs are cut out of it, and over what span. The FreeCAD layer
(``geometry.py``) turns each :class:`Cut` into a tool solid and subtracts it.

The rule that makes the walls interference free
------------------------------------------------

Every cut removes from the *upper* log of an overlapping pair the *uncut*
(raw) shape of the *lower* log, never the other way round. Each log's final
solid is therefore a subset of its raw solid with every overlapping lower
raw solid removed, so for any pair ``lower``, ``upper``::

    final(upper) & final(lower)  is inside  final(upper) & raw(lower)  =  empty

That covers both kinds of overlap at once:

* ``groove``: two logs of one wall, one course apart, overlap by ``D - H``
  along their whole length. The upper log gets a lateral (long) groove on its
  underside, scribed to the top of the log below: a cove of width
  ``sqrt(D^2 - H^2)`` and depth ``D - H`` for equal round logs.
* ``saddle``: two crossing logs of neighbouring walls at a corner, half a
  course apart, overlap by ``D - H/2``. The upper log gets a cup (the saddle
  or round notch) on its underside that fits over the top of the crossing
  log below. The cup faces down, as in the North American scribe-fit
  round notch (ILBA glossary: "a partial circle on the underside"), so it
  cannot collect water. The lower log's top is left round. Note that the
  traditional Nordic *rundknut* / *laft* usually cuts both faces (an upper
  and a lower *hak* around a shaped neck); that is a separate, future type.
  This is K3-Cottage's "notch by shape" with upper notch depth ``hUp = 0``
  ("the notch should be cut fully on the bottom"), total depth
  ``Height - HRow/2``.

Crossing logs that sit at the same elevation (the one corner of an odd
closed plan, or an explicit half-log choice) cannot be joined by a cup on
one side only; they are reported and left overlapping.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .layout import EPS, Layout, Log

LogKey = Tuple[int, int]  # (wall index, course index)

NOTCH_NONE = "none"
NOTCH_SADDLE = "saddle"
NOTCH_TYPES = (NOTCH_NONE, NOTCH_SADDLE)

#: ILBA Log Building Standards (2000), 2.D.4: long groove width at most 3/8
#: of the log diameter.
ILBA_MAX_GROOVE_FRACTION = 3.0 / 8.0
#: ILBA Log Building Standards (2000), 2.E.2: log extensions at least 23 cm,
#: measured from the notch edge.
ILBA_MIN_EXTENSION = 230.0

#: ILBA 2000, 2.D.6: groove depth at most 1/4 of the log diameter.
ILBA_MAX_GROOVE_DEPTH_FRACTION = 1.0 / 4.0
#: ILBA 2000, 2.D.3: long groove at least 6.3 cm wide (narrower allowed for
#: at most 30.5 cm continuous).
ILBA_MIN_GROOVE_WIDTH = 63.0
#: ILBA 2000, 3.B.4: at least 1/3 of the original diameter left uncut at a
#: notch (dovetails exempt, 3.B.5).
ILBA_MIN_UNCUT_FRACTION = 1.0 / 3.0

#: Extra length of a saddle tool beyond the crossing footprint, as a fraction
#: of the diameter, so the tool fully spans the cup.
_SADDLE_MARGIN = 0.25


def key(log: Log) -> LogKey:
    return (log.wall, log.course)


def groove_width(diameter: float, course_height: float) -> float:
    """Width of a lateral groove scribed to an equal round log below.

    Two circles of radius ``D/2`` whose centres are ``H`` apart intersect on
    a chord of length ``sqrt(D^2 - H^2)``.
    """
    if course_height >= diameter:
        return 0.0
    return math.sqrt(diameter * diameter - course_height * course_height)


def groove_depth(diameter: float, course_height: float) -> float:
    """Depth of that groove: the vertical overlap ``D - H``."""
    return max(0.0, diameter - course_height)


def max_course_height_gap(diameter: float) -> float:
    """Smallest course height whose groove width meets ILBA's 3/8 D limit."""
    f = ILBA_MAX_GROOVE_FRACTION
    return diameter * math.sqrt(1.0 - f * f)


def saddle_depth(diameter: float, course_height: float) -> float:
    """Vertical depth of the cup in the upper log, ``D - H/2``.

    Crossing walls are shifted half a course, so the upper log's axis is
    ``H/2`` above the lower one's and the two overlap by ``D - H/2``.
    """
    return max(0.0, diameter - course_height / 2.0)


def saddle_uncut(diameter: float, course_height: float) -> float:
    """Wood left above a saddle cup cut fully on the underside: ``H/2``.

    The cup reaches up to the top of the crossing log, ``D - H/2`` above the
    upper log's bottom, leaving ``H/2`` of the original diameter.
    """
    return diameter - saddle_depth(diameter, course_height)


def notch_half_extent(d_self: float, d_cross: float, angle_deg: float) -> float:
    """Farthest reach, along a log's axis, of the crossing log's footprint.

    Measured from the plan crossing point. The crossing log covers a strip
    of half width ``R_c`` about its own axis; on a log of radius ``R_s``
    crossing it at angle ``a`` the strip reaches ``R_c / sin a`` along the
    axis line and ``R_c / sin a + R_s |cot a|`` at the log's side. At 90
    degrees this is just ``R_c``.
    """
    a = math.radians(angle_deg)
    s = abs(math.sin(a))
    if s < 1e-6:
        return math.inf
    return d_cross / 2.0 / s + d_self / 2.0 * abs(math.cos(a)) / s


def extension_past_notch(projection: float, d_self: float, d_cross: float,
                         angle_deg: float) -> float:
    """Log extension measured from the (farthest) notch edge."""
    return projection - notch_half_extent(d_self, d_cross, angle_deg)


@dataclass(frozen=True)
class Cut:
    """Remove (part of) the raw ``lower`` log from the ``upper`` log.

    ``s0``/``s1`` bound the tool along the lower log's axis, measured from
    its start point. A groove spans the whole log (slightly beyond, so no
    end faces coincide); a saddle spans the crossing footprint only, which
    keeps the boolean small.
    """

    kind: str  # "groove" or "saddle"
    upper: LogKey
    lower: LogKey
    s0: float
    s1: float
    corner: Optional[int] = None


@dataclass
class NotchPlan:
    cuts: Dict[LogKey, List[Cut]] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def cuts_for(self, log: Log) -> List[Cut]:
        return self.cuts.get(key(log), [])

    @property
    def all_cuts(self) -> List[Cut]:
        return [c for cs in self.cuts.values() for c in cs]


def _overlap(lower: Log, upper: Log) -> bool:
    return lower.top > upper.bottom + EPS


def _axis_param(log: Log, p: Tuple[float, float]) -> float:
    """Distance along ``log``'s axis (from its start) of plan point ``p``."""
    dx, dy = log.end[0] - log.start[0], log.end[1] - log.start[1]
    L = math.hypot(dx, dy)
    return ((p[0] - log.start[0]) * dx + (p[1] - log.start[1]) * dy) / L


def plan_notches(layout: Layout, notch_type: str = NOTCH_SADDLE,
                 long_groove: bool = True) -> NotchPlan:
    """Every cut for every log of ``layout``, plus fit warnings."""
    if notch_type not in NOTCH_TYPES:
        raise ValueError(f"unknown notch type {notch_type!r}")
    params = layout.params
    plan = NotchPlan()

    def add(c: Cut) -> None:
        plan.cuts.setdefault(c.upper, []).append(c)

    # Lateral grooves between logs of one wall.
    if long_groove:
        for wall in layout.walls:
            logs = sorted(wall.logs, key=lambda lg: lg.z)
            for j, up in enumerate(logs):
                for lo in logs[:j]:
                    if up.z - lo.z > EPS and _overlap(lo, up):
                        add(Cut("groove", key(up), key(lo), -1.0, lo.length + 1.0))
        D, H = params.diameter, params.course_height
        w, dep = groove_width(D, H), groove_depth(D, H)
        if w > ILBA_MAX_GROOVE_FRACTION * D + EPS:
            plan.warnings.append(
                f"lateral groove width {w:.0f} mm (for D {D:g}, course height {H:g}) "
                f"exceeds ILBA's 3/8 D = {ILBA_MAX_GROOVE_FRACTION * D:.0f} mm; "
                f"a course height of at least {max_course_height_gap(D):.0f} mm keeps it within"
            )
        elif 0 < w < ILBA_MIN_GROOVE_WIDTH - EPS:
            plan.warnings.append(
                f"lateral groove width {w:.0f} mm is below ILBA's minimum of "
                f"{ILBA_MIN_GROOVE_WIDTH:.0f} mm"
            )
        if dep > ILBA_MAX_GROOVE_DEPTH_FRACTION * D + EPS:
            plan.warnings.append(
                f"lateral groove depth {dep:.0f} mm exceeds ILBA's 1/4 D = "
                f"{ILBA_MAX_GROOVE_DEPTH_FRACTION * D:.0f} mm"
            )
    if notch_type == NOTCH_SADDLE and layout.corners:
        D, H = params.diameter, params.course_height
        left = saddle_uncut(D, H)
        if left < ILBA_MIN_UNCUT_FRACTION * D - EPS:
            plan.warnings.append(
                f"saddle notch leaves {left:.0f} mm uncut (H/2), below ILBA's 1/3 D = "
                f"{ILBA_MIN_UNCUT_FRACTION * D:.0f} mm"
            )

    # Corner notches.
    for c in layout.corners:
        c.notch = notch_type
        if notch_type == NOTCH_NONE:
            continue
        wa, wb = layout.walls[c.wall_in], layout.walls[c.wall_out]
        conflict = False
        short = None
        for la in wa.logs:
            for lb in wb.logs:
                if abs(la.z - lb.z) <= EPS:
                    conflict = True
                    continue
                lo, up = (la, lb) if la.z < lb.z else (lb, la)
                if not _overlap(lo, up):
                    continue
                reach = notch_half_extent(up.diameter, lo.diameter, c.angle_deg)
                half = reach + _SADDLE_MARGIN * lo.diameter
                sc = _axis_param(lo, c.point)
                s0, s1 = max(0.0, sc - half), min(lo.length, sc + half)
                add(Cut(NOTCH_SADDLE, key(up), key(lo), s0, s1, c.index))
        if conflict:
            plan.warnings.append(
                f"corner {c.index}: walls {c.wall_in} and {c.wall_out} have logs at the "
                "same elevation; those crossings are not notched and still overlap"
            )
        # ILBA minimum extension past the notch edge, for each wall's logs.
        for w_self, w_cross, proj in (
            (wa, wb, wa.projection_end),
            (wb, wa, wb.projection_start),
        ):
            ext = extension_past_notch(proj, params.diameter, params.diameter, c.angle_deg)
            if ext < ILBA_MIN_EXTENSION - EPS:
                short = ext if short is None else min(short, ext)
        if short is not None:
            plan.warnings.append(
                f"corner {c.index}: log extension past the notch edge is {short:.0f} mm, "
                f"below ILBA's minimum of {ILBA_MIN_EXTENSION:.0f} mm "
                "(increase the projection)"
            )
    return plan
