"""Corner notches and lateral grooves: pure Python, no FreeCAD import.

Works on a :class:`~freecad.knut.layout.Layout` and decides, for every log,
which other logs are cut out of it, and over what span. The FreeCAD layer
(``geometry.py``) turns each :class:`Cut` into a tool solid and subtracts it.

The rule that makes the walls interference free
------------------------------------------------

Every log ``L`` has its *own removals* ``R(L)``: wood it gives up by itself
(the Nordic hexagonal neck, its share of a corner joint on its top). Its
*shaped* solid is ``S(L) = raw(L) - R(L)``. Every cut then removes from the
*upper* log of an overlapping pair the *shaped lower* log, never the other
way round::

    final(L) = S(L) - union of S(K) for every lower log K overlapping L

So ``final(lower)`` is inside ``S(lower)`` and ``final(upper)`` is outside
it: no pair can intersect, whatever the removals are. (Step 2 had no
removals, so the tool was simply the raw lower log.) The removals only
decide *where* the two logs meet; choosing each one as part of the upper
log's own shaped section keeps every pair in full contact.

* ``groove``: two logs of one wall, one course apart, overlap by ``D - H``
  along their whole length. The upper log gets a lateral (long) groove on its
  underside, scribed to the top of the log below: a cove of width
  ``sqrt(D^2 - H^2)`` and depth ``D - H`` for equal round logs.
* ``saddle``: two crossing logs of neighbouring walls at a corner, half a
  course apart, overlap by ``D - H/2``. The upper log gets a cup (the round
  notch) on its underside that fits over the crossing log below. With
  ``notch_top_depth = 0`` (K3-Cottage ``hUp = 0``, "the notch should be cut
  fully on the bottom") the cup faces down, as in the North American
  scribe-fit round notch (ILBA glossary: "a partial circle on the
  underside"), and cannot collect water. ``hUp > 0`` gives the lower log a
  ``TopHak``: the upper log's round section above ``top - hUp`` is removed
  from it, and the upper cup only reaches that level.
* ``nordic``: the Swedish/Norwegian double-notched knut (rundknut, laft;
  Bjork 2021). Every log is shaped to a hexagonal neck over the crossing
  footprint (``Neck``), and every lower log loses the upper crossing log's
  neck section above the level midway between the two axes (``TopHak``,
  the *overhak*). The upper log's *underhak* follows from the rule: it is
  cut by the lower log's neck below that level.

Crossing logs that sit at the same elevation (the one corner of an odd
closed plan, or an explicit half-log choice) cannot be joined by a cup on
one side only; they are reported and left overlapping.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from .layout import (  # noqa: F401
    EPS,
    TEE_BLIND,
    FLAT_SIDED,
    ILBA_MIN_EXTENSION,
    PROFILE_DLOG,
    PROFILE_ROUND,
    PROFILE_SQUARE,
    PROFILE_TWO_SIDED,
    Layout,
    Log,
    Section,
    notch_half_extent,
)

LogKey = Tuple[int, int]  # (wall index, course index)

NOTCH_NONE = "none"
NOTCH_SADDLE = "saddle"
NOTCH_NORDIC = "nordic"
NOTCH_ENKELHAK = "enkelhak"
NOTCH_DOVETAIL = "dovetail"
NOTCH_HALF_DOVETAIL = "half_dovetail"
NOTCH_TYPES = (NOTCH_NONE, NOTCH_SADDLE, NOTCH_NORDIC, NOTCH_ENKELHAK, NOTCH_DOVETAIL,
               NOTCH_HALF_DOVETAIL)
#: Hexagonal-neck knuts (Bjork 2021).
NORDIC = (NOTCH_NORDIC, NOTCH_ENKELHAK)
DOVETAILS = (NOTCH_DOVETAIL, NOTCH_HALF_DOVETAIL)

#: Dovetail slope (notch drop). Stonehouse (BC Log School 2020, "Getting to
#: Know the Dovetail Notch"): "approximately 15 degrees"; Gott (Mother Earth
#: News) uses 1:3 (18.4 degrees) for half dovetails; Underhill 1:6 (9.5).
DEFAULT_DOVETAIL_SLOPE = 15.0
#: Dovetails are built for corners whose turn has |sin| at least this
#: (30 to 150 degrees); sharper corners fall back to the by-shape rule.
MIN_DOVETAIL_SIN = 0.5

#: Which notch types each profile supports. The saddle rule (cut the upper
#: log by the shaped lower one) is K3-Cottage's "notch by shape", valid "for
#: walls and beams of any material": on a square log it gives a boxed lap.
#: The Nordic knut needs the round top and bottom its hexagonal neck is
#: bound to (Bjork 2021: the same for round and "bilat" logs, the flat
#: sides no narrower than the hexagon's middle points), so not square logs.
VALID_NOTCHES = {
    PROFILE_ROUND: (NOTCH_NONE, NOTCH_SADDLE, NOTCH_NORDIC, NOTCH_ENKELHAK),
    PROFILE_DLOG: (NOTCH_NONE, NOTCH_SADDLE, NOTCH_NORDIC, NOTCH_ENKELHAK),
    PROFILE_TWO_SIDED: (NOTCH_NONE, NOTCH_SADDLE, NOTCH_NORDIC, NOTCH_ENKELHAK),
    PROFILE_SQUARE: (NOTCH_NONE, NOTCH_SADDLE, NOTCH_DOVETAIL, NOTCH_HALF_DOVETAIL),
}
# Dovetails need flat faces inside and out (the tail of one log ends flush
# with the outer face of the crossing wall): hewn, square and two-sided logs.
VALID_NOTCHES[PROFILE_TWO_SIDED] += (NOTCH_DOVETAIL, NOTCH_HALF_DOVETAIL)


def effective_notch(notch_type: str, profile_kind: str) -> str:
    """The notch type actually cut: invalid combinations fall back to saddle."""
    return notch_type if notch_type in VALID_NOTCHES.get(profile_kind, ()) else NOTCH_SADDLE


def flush_corners(notch_type: str, profile_kind: str) -> bool:
    """Whether log ends stop flush at the corners (dovetails: no projection)."""
    return effective_notch(notch_type, profile_kind) in DOVETAILS
#: Profiles whose lateral groove is scribed to the round top of the log
#: below (a cope). Square logs sit flat on flat (K3 square log: course
#: height = profile height) and get no groove.
SCRIBED = (PROFILE_ROUND, PROFILE_DLOG, PROFILE_TWO_SIDED)

#: Nordic knut: neck width at the log's mid height as a fraction of D.
#: Bjork 2021 (Timmerknuten, p. 33 and Fig. 48): 140 mm between the middle
#: points of the hexagon for a 220 mm log, 140/220 = 0.636.
DEFAULT_NECK_WIDTH_FACTOR = 0.64
#: Notch top depths below this (mm) are treated as zero.
MIN_TOP_DEPTH = 0.1
#: KNL-002 (Norwegian log building industry norm) 7.1: long groove
#: ("medfar") at least 45 % of the (smallest) log diameter in outer walls.
KNL_MIN_GROOVE_FRACTION = 0.45

#: ILBA Log Building Standards (2000), 2.D.4: long groove width at most 3/8
#: of the log diameter.
ILBA_MAX_GROOVE_FRACTION = 3.0 / 8.0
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


def section_groove(sec: Section, course_height: float) -> Tuple[float, float]:
    """(width, depth) of the groove an equal log below cuts into ``sec``.

    The overlap of two equal sections ``H`` apart is widest at mid height,
    ``H/2`` above the lower axis, where the two outlines cross (for round
    logs the chord ``sqrt(D^2 - H^2)``); the flat faces of a two-sided log
    or D-log clip it. Depth is the vertical overlap, profile height - H.
    """
    depth = max(0.0, sec.height - course_height)
    if depth <= EPS:
        return 0.0, 0.0
    l_lo, r_lo = sec.lateral_at(course_height / 2.0)
    l_up, r_up = sec.lateral_at(-course_height / 2.0)
    return min(l_lo, l_up) + min(r_lo, r_up), depth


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


def extension_past_notch(projection: float, d_self: float, d_cross: float,
                         angle_deg: float) -> float:
    """Log extension measured from the (farthest) notch edge."""
    return projection - notch_half_extent(d_self, d_cross, angle_deg)


@dataclass(frozen=True)
class Hexagon:
    """Nordic knut neck section, in a log's own cross-section plane.

    Six vertices: top and bottom pairs ``top_w`` apart at ``+-half_h``
    from the axis (on the log's circle when ``top_w`` is the groove width
    and ``half_h = H/2``), middle pair ``mid_w`` apart at axis height.
    Coordinates are (lateral, vertical) relative to the axis.
    """

    top_w: float
    mid_w: float
    half_h: float

    def vertices(self):
        a, b, h = self.top_w / 2.0, self.mid_w / 2.0, self.half_h
        return [(a, h), (b, 0.0), (a, -h), (-a, -h), (-b, 0.0), (-a, h)]

    def clipped_above(self, z: float):
        """Vertices of the part of the hexagon with vertical >= z."""
        pts = self.vertices()
        out = []
        n = len(pts)
        for i in range(n):
            p, q = pts[i], pts[(i + 1) % n]
            pin, qin = p[1] >= z - EPS, q[1] >= z - EPS
            if pin:
                out.append(p)
            if pin != qin:
                t = (z - p[1]) / (q[1] - p[1])
                out.append((p[0] + t * (q[0] - p[0]), z))
        clean = []
        for pt in out:
            if not clean or math.dist(pt, clean[-1]) > 1e-9:
                clean.append(pt)
        if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= 1e-9:
            clean.pop()
        return clean


@dataclass(frozen=True)
class Neck:
    """Own shaping of a log: cut to ``hexagon`` over ``[s0, s1]`` of its axis."""

    corner: int
    s0: float
    s1: float
    hexagon: Hexagon


@dataclass(frozen=True)
class TopHak:
    """Own shaping of a lower log: the part of the crossing ``upper`` log's
    (shaped) section above ``z_m`` is removed from it.

    This is the lower log's share of the joint (K3-Cottage ``hUp``, the
    Nordic *overhak*). ``u0``/``u1`` bound the removal along the upper log's
    axis, ``s0``/``s1`` its footprint along the lower log's own axis.
    ``hexagon`` is None for a round upper section (saddle with hUp).
    """

    upper: LogKey
    corner: int
    z_m: float
    u0: float
    u1: float
    s0: float
    s1: float
    hexagon: Optional[Hexagon] = None
    #: Floor used when this removal is taken off a *tool* for the upper log.
    #: Above ``z_m`` it leaves a gap of ``z_tool - z_m`` (notch gap); None
    #: means ``z_m`` (full contact). Safe: the tool then keeps less than the
    #: lower log lost, never more.
    z_tool: Optional[float] = None
    #: Range along the upper axis used for the tool (narrower than
    #: ``u0``/``u1``: a lateral gap); None = the same.
    u_tool: Optional[Tuple[float, float]] = None

    @property
    def tool_floor(self) -> float:
        return self.z_m if self.z_tool is None else self.z_tool


@dataclass(frozen=True)
class PlaneHak:
    """Own shaping of a lower log at a dovetail: everything above the plane
    ``z = z0 - ta * a - tb * b`` inside the crossing footprint is removed.

    ``a`` is the distance from the corner point along ``e_lo`` (the lower
    log's axis, towards its end), ``b`` along ``e_up`` (the upper log's axis,
    towards its end). The footprint is ``a0 <= a <= a1``, ``b0 <= b <= b1``.
    ``s0``/``s1`` bound it along the lower log's own axis. ``lift`` raises
    the plane when the removal is taken off a tool (notch gap).
    """

    upper: LogKey
    corner: int
    point: Tuple[float, float]
    e_lo: Tuple[float, float]
    e_up: Tuple[float, float]
    z0: float
    ta: float
    tb: float
    a0: float
    a1: float
    b0: float
    b1: float
    s0: float
    s1: float
    lift: float = 0.0

    def z_at(self, a: float, b: float, as_tool: bool = False) -> float:
        return self.z0 - self.ta * a - self.tb * b + (self.lift if as_tool else 0.0)

    def corners_plan(self):
        """Footprint corners in plan with their (a, b), counter-clockwise in (a, b)."""
        px, py = self.point
        out = []
        for a, b in ((self.a0, self.b0), (self.a1, self.b0), (self.a1, self.b1),
                     (self.a0, self.b1)):
            out.append(((px + a * self.e_lo[0] + b * self.e_up[0],
                         py + a * self.e_lo[1] + b * self.e_up[1]), a, b))
        return out


@dataclass(frozen=True)
class Cut:
    """Remove (part of) the ``lower`` log, as shaped, from the ``upper`` log.

    The tool is the raw lower log over ``[s0, s1]`` along its axis minus the
    lower log's own shaping (its ``Neck`` and ``TopHak`` removals) inside
    that span. ``s0``/``s1`` are measured from the lower log's start point.
    A groove spans the whole log (slightly beyond, so no end faces
    coincide); a corner cut spans the crossing footprint only, which keeps
    the boolean small.
    """

    kind: str  # "groove", "saddle" or "nordic"
    upper: LogKey
    lower: LogKey
    s0: float
    s1: float
    corner: Optional[int] = None
    #: Saddle with hUp = 0 only: crown gap at the top of the cup. The tool
    #: also takes the lower log's circle lifted by ``gap`` above its top, a
    #: crescent ``gap`` high at the crown that runs out on the cup flanks,
    #: so the cup still bears on its scribed edges.
    gap: float = 0.0


@dataclass(frozen=True)
class Opening:
    """A door, window or plain opening through one wall (input).

    ``offset`` is measured along the wall axis from the wall's start point
    (its plan corner) to the near side of the opening; ``sill`` is the
    bottom above the base plane. ``slot_width``/``slot_depth`` > 0 cut a
    vertical slot (keyway) into every log end at both jambs, centred on the
    axis, for a spline or jamb post the logs can settle along (ILBA 5.D:
    "Both sides of each opening shall be keyed vertically"; Gott: "spline
    notches are cut 1-1/2 inches wide and 4 inches deep"; Norwegian
    *beitski*, Swedish *gåt*).
    """

    wall: int
    offset: float
    width: float
    sill: float
    height: float
    slot_width: float = 0.0
    slot_depth: float = 0.0
    name: str = ""
    #: Settling space above the frame (ILBA 5.A): the logs are sawn to
    #: ``height + settling``; ``height`` is the frame (buck) height.
    settling: float = 0.0
    #: Buck / T-beitski flange thickness at each jamb (0: no buck solids).
    buck: float = 0.0
    #: What ``offset`` is measured from: ``"start"`` (the wall's start
    #: point, to the near jamb), ``"end"`` (the wall's end point back to the
    #: far jamb) or ``"centre"`` (the opening's centre from the wall's
    #: middle, positive towards the end). Resolved by :func:`resolve_opening`.
    anchor: str = "start"
    #: Course-relative height (>= 0 to use): the opening starts at the
    #: underside of non-gable course ``sill_course`` and the logs are sawn
    #: up to the top of course ``head_course``; ``sill``/``height`` are then
    #: derived. With ``settling_rate`` >= 0 (percent) the frame is
    #: ``cut / (1 + rate)``, otherwise ``cut - settling``.
    sill_course: int = -1
    head_course: int = -1
    settling_rate: float = -1.0
    #: Warnings from :func:`resolve_opening`, reported by the planner.
    notes: Tuple[str, ...] = ()

    @property
    def cut_height(self) -> float:
        return self.height + max(0.0, self.settling)

    @property
    def resolved(self) -> bool:
        return (self.anchor == "start" and self.sill_course < 0 and self.head_course < 0
                and self.settling_rate < 0)


#: Opening anchors (``Opening.anchor``).
ANCHOR_START, ANCHOR_END, ANCHOR_CENTRE = "start", "end", "centre"


def resolve_opening(layout: Layout, op: Opening) -> Opening:
    """``op`` with its position in absolute wall terms (offset from the
    wall's start point, sill and frame height above the base), computed
    from the current layout, so openings tied to a corner, the wall's
    middle or to courses follow edits of the wall length, course height and
    log count. Anything that no longer fits is clamped and reported in
    ``notes``; the planner adds the usual fit checks on the result."""
    if op.resolved or not 0 <= op.wall < len(layout.walls):
        return op
    from dataclasses import replace

    label = op.name or f"opening in wall {op.wall}"
    notes = list(op.notes)
    wall = layout.walls[op.wall]
    L = wall.axis_length
    if op.anchor == ANCHOR_END:
        offset = L - op.offset - op.width
    elif op.anchor == ANCHOR_CENTRE:
        offset = (L - op.width) / 2.0 + op.offset
    else:
        offset = op.offset
    sill, height, settling = op.sill, op.height, op.settling
    logs = [lg for lg in wall.logs if not lg.gable]
    base = layout.params.base
    if logs and (op.sill_course >= 0 or op.head_course >= 0):
        n = len(logs)

        def course(k, what):
            if k > n - 1:
                notes.append(f"{label}: {what} course {k} no longer exists (the wall has "
                             f"{n} courses, 0 to {n - 1}); using course {n - 1}")
                return n - 1
            return k

        if op.sill_course >= 0:
            ks = course(op.sill_course, "sill")
            sill = logs[ks].bottom - base
        if op.head_course >= 0:
            kh = course(op.head_course, "head")
            if op.sill_course >= 0 and kh < ks:
                notes.append(f"{label}: head course {kh} is below sill course {ks}; "
                             f"using course {ks}")
                kh = ks
            cut = logs[kh].top - base - sill
            if cut <= 0:
                notes.append(f"{label}: head course {kh} is not above the sill")
            elif op.settling_rate >= 0:
                height = cut / (1.0 + op.settling_rate / 100.0)
                settling = cut - height
            else:
                settling = min(max(0.0, op.settling), cut)
                height = cut - settling
                if height <= 0:
                    notes.append(f"{label}: settling space {op.settling:.0f} mm fills the "
                                 f"{cut:.0f} mm between sill and head course")
        elif op.settling_rate >= 0:
            settling = op.settling_rate / 100.0 * height
    elif op.settling_rate >= 0:
        settling = op.settling_rate / 100.0 * height
    return replace(op, offset=offset, sill=sill, height=height, settling=settling,
                   anchor=ANCHOR_START, sill_course=-1, head_course=-1,
                   settling_rate=-1.0, notes=tuple(notes))


@dataclass(frozen=True)
class BoxCut:
    """Own removal: a box in a log's frame, ``s`` along the axis, ``u``
    lateral, ``v`` vertical (both relative to the axis). Openings and their
    jamb slots."""

    s0: float
    s1: float
    v0: float
    v1: float
    u0: float = -math.inf
    u1: float = math.inf
    what: str = "opening"


@dataclass(frozen=True)
class RoofCut:
    """Own removal of a gable log: everything above the roof plane
    ``z = z0 + slope * ((p - point) . normal)`` over ``[s0, s1]`` of its axis."""

    point: Tuple[float, float]
    normal: Tuple[float, float]
    z0: float
    slope: float
    s0: float
    s1: float

    def z_at(self, x: float, y: float) -> float:
        return self.z0 + self.slope * ((x - self.point[0]) * self.normal[0]
                                       + (y - self.point[1]) * self.normal[1])


@dataclass(frozen=True)
class MemberCut:
    """Own removal of a wall log: the shape of a member (floor joist,
    ceiling beam, rafter, roof board, foundation block; ``members.Member``)
    that passes through it. The member stays whole."""

    member: object
    s0: float = -math.inf
    s1: float = math.inf


Removal = object  # Neck, TopHak, PlaneHak, BoxCut, RoofCut or MemberCut

#: ILBA 2000, 5.F: openings at least 25.4 cm (10 in) plus half the log
#: diameter from the centreline of an intersecting wall.
ILBA_OPENING_CLEARANCE = 254.0
#: Wood left above or below an opening in a log it cuts, below which the
#: planner warns (K3-Cottage's "Minimum residue of sawcut" idea).
MIN_RESIDUE = 40.0



@dataclass
class NotchPlan:
    cuts: Dict[LogKey, List[Cut]] = field(default_factory=dict)
    #: Each log's own shaping, removed from it and from the tools made of it.
    removals: Dict[LogKey, List[Removal]] = field(default_factory=dict)
    warnings: List[str] = field(default_factory=list)

    def cuts_for(self, log: Log) -> List[Cut]:
        return self.cuts.get(key(log), [])

    def removals_for(self, log: Log) -> List[Removal]:
        return self.removals.get(key(log), [])

    def tool_removals(self, cut: Cut) -> List[Removal]:
        """The lower log's own removals that fall inside the tool span.

        Opening boxes, slots and member cuts (joists, rafters, boards) are
        left out: a tool that keeps more than
        the lower log only removes more from the upper one (never causes
        interference), and logs are grooved and notched along their whole
        length before openings are sawn, so the header over a door keeps its
        full groove.
        """
        return [r for r in self.removals.get(cut.lower, [])
                if not isinstance(r, (BoxCut, MemberCut))
                and r.s1 > cut.s0 + EPS and r.s0 < cut.s1 - EPS]

    @property
    def all_cuts(self) -> List[Cut]:
        return [c for cs in self.cuts.values() for c in cs]

    @property
    def all_removals(self) -> List[Removal]:
        return [r for rs in self.removals.values() for r in rs]


def _overlap(lower: Log, upper: Log) -> bool:
    return lower.top > upper.bottom + EPS


def _axis_param(log: Log, p: Tuple[float, float]) -> float:
    """Distance along ``log``'s axis (from its start) of plan point ``p``."""
    dx, dy = log.end[0] - log.start[0], log.end[1] - log.start[1]
    L = math.hypot(dx, dy)
    return ((p[0] - log.start[0]) * dx + (p[1] - log.start[1]) * dy) / L


def _outward(log: Log, c) -> Tuple[float, float]:
    """Unit plan vector along ``log``'s axis, pointing to its end past corner ``c``."""
    dx, dy = log.end[0] - log.start[0], log.end[1] - log.start[1]
    L = math.hypot(dx, dy)
    ux, uy = dx / L, dy / L
    if log.start_corner == c.index and log.end_corner != c.index:
        return (-ux, -uy)
    if log.end_corner == c.index:
        return (ux, uy)
    # Mid-log crossing (T-junction host): not used by dovetails.
    return (ux, uy)


def neck_hexagon(diameter: float, course_height: float,
                 neck_width_factor: float = DEFAULT_NECK_WIDTH_FACTOR) -> Hexagon:
    """The Nordic knut neck for equal round logs.

    Top and bottom vertices sit where the log's circle meets the logs above
    and below in its wall (Bjork: the top/bottom width is "the width of the
    long groove", the points "always bound to the ring"), i.e. at ``+-H/2``
    and ``groove_width(D, H)`` apart. The middle width is
    ``neck_width_factor * D``, kept between the groove width and ``D``.
    """
    w = groove_width(diameter, course_height)
    m = min(max(neck_width_factor * diameter, w), diameter)
    return Hexagon(w, m, course_height / 2.0)


def plan_notches(layout: Layout, notch_type: str = NOTCH_SADDLE,
                 long_groove: bool = True, notch_top_depth: float = 0.0,
                 neck_width_factor: float = DEFAULT_NECK_WIDTH_FACTOR,
                 notch_gap: float = 0.0,
                 dovetail_slope: float = DEFAULT_DOVETAIL_SLOPE,
                 openings=(), inhak_depth: float = 0.0) -> NotchPlan:
    """Every cut and own removal for every log of ``layout``, plus warnings.

    ``notch_top_depth`` is K3-Cottage's ``hUp`` for the saddle: how much of
    the notch is cut into the top of the lower log (0 = all of it in the
    underside of the upper log). The Nordic knut splits each crossing at
    mid height between the two axes (Bjork 2021).

    ``notch_gap`` leaves a vertical gap in each corner joint instead of full
    contact (ILBA 3.B.3 compression gap; Bjork's space for caulking): half
    below and half above the meeting level when the joint has one (Nordic,
    saddle with hUp), or at the crown of the cup for a plain saddle.
    """
    if notch_type not in NOTCH_TYPES:
        raise ValueError(f"unknown notch type {notch_type!r}")
    params = layout.params
    D, H = params.diameter, params.course_height
    plain = [lg for lg in layout.logs if not lg.sill]
    sec = plain[0].section if plain else params.profile.section(H)
    kind = sec.kind
    plan = NotchPlan()
    if notch_type not in VALID_NOTCHES.get(kind, ()):
        plan.warnings.append(
            f"notch type {notch_type!r} is not valid for the {kind!r} profile; "
            "corners are cut by shape (saddle rule) instead"
        )
        notch_type = NOTCH_SADDLE
    dove_t = math.tan(math.radians(max(0.0, min(float(dovetail_slope), 45.0))))

    def add(c: Cut) -> None:
        plan.cuts.setdefault(c.upper, []).append(c)

    def remove(k: LogKey, r: Removal) -> None:
        plan.removals.setdefault(k, []).append(r)

    # Lateral grooves between logs of one wall.
    if long_groove:
        for wall in layout.walls:
            logs = sorted(wall.logs, key=lambda lg: lg.z)
            for j, up in enumerate(logs):
                for lo in logs[:j]:
                    if up.z - lo.z > EPS and _overlap(lo, up):
                        add(Cut("groove", key(up), key(lo), -1.0, lo.length + 1.0))
        w, dep = section_groove(sec, H)
        if kind == PROFILE_SQUARE:
            if dep > EPS:
                plan.warnings.append(
                    f"course height {H:g} is below the square profile height "
                    f"{sec.height:g}: each log loses {dep:g} mm across its whole underside "
                    "(square logs sit flat on flat; set the course height to the profile height)"
                )
        else:
            if kind != PROFILE_ROUND and dep > EPS and w >= sec.width - EPS:
                plan.warnings.append(
                    f"lateral groove ({groove_width(D, H):.0f} mm scribed) is as wide as the "
                    f"{sec.width:g} mm flat-to-flat width: the underside is cut away completely"
                )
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
            if notch_type in NORDIC and w < KNL_MIN_GROOVE_FRACTION * D - EPS:
                plan.warnings.append(
                    f"long groove (medfar) width {w:.0f} mm is below KNL-002's 45 % of D = "
                    f"{KNL_MIN_GROOVE_FRACTION * D:.0f} mm (course height at most "
                    f"{D * math.sqrt(1 - KNL_MIN_GROOVE_FRACTION ** 2):.0f} mm); "
                    "ILBA's 3/8 D maximum and KNL-002's minimum cannot both hold"
                )
    Hp = sec.height  # profile height (D for round logs)
    overlap = saddle_depth(Hp, H)
    hup = 0.0
    if notch_type == NOTCH_SADDLE:
        hup = float(notch_top_depth)
        if hup < -EPS or hup > overlap + EPS:
            plan.warnings.append(
                f"notch top depth (hUp) {hup:g} mm is outside 0 to {overlap:.0f} mm "
                "(the crossing overlap D - H/2); clamped"
            )
        hup = min(max(hup, 0.0), overlap)
        if hup < MIN_TOP_DEPTH:
            hup = 0.0
        if hup > 0 and layout.corners:
            plan.warnings.append(
                f"notch top depth (hUp) {hup:g} mm cuts a cup into the top of the lower "
                "log, which can hold water (ILBA 3.A wants self-draining notches)"
            )
    if notch_type in (NOTCH_SADDLE,) + NORDIC and layout.corners:
        left = saddle_uncut(Hp, H)
        if left < ILBA_MIN_UNCUT_FRACTION * Hp - EPS:
            plan.warnings.append(
                f"corner notch leaves {left:.0f} mm uncut (H/2), below ILBA's 1/3 D = "
                f"{ILBA_MIN_UNCUT_FRACTION * Hp:.0f} mm"
            )
    hexagon = neck_hexagon(D, H, neck_width_factor) if notch_type in NORDIC else None
    # Enkelhaksknut (Bjork 2021, drawings KBY612-02-01/02): the overhak floor
    # is a threshold (troskel) on the outer side, with a deeper inhak on the
    # inner side that takes a tooth of the upper log. Bjork: the inhak ends
    # "1/4 av bredden -5mm fran centrum", the tooth's vertical side "1/4 av
    # bredden +5mm": B/4 from the centre with a 10 mm gap, B = the middle
    # width of the hexagon. Its depth is not dimensioned; H/8 (U/4, U = H/2
    # the uppstick) is read off the drawing's section A-A.
    d_inhak = 0.0
    if notch_type == NOTCH_ENKELHAK:
        d_inhak = float(inhak_depth) if inhak_depth and inhak_depth > 0 else H / 8.0
        if d_inhak > H / 4.0 - EPS:
            plan.warnings.append(
                f"inhak depth {d_inhak:g} mm reaches the lower meeting level (H/4 = "
                f"{H / 4:.0f} mm); clamped")
            d_inhak = H / 4.0 - 1.0
    if hexagon is not None and kind != PROFILE_ROUND and layout.corners:
        l_mid, r_mid = sec.lateral_at(0.0)
        if min(l_mid, r_mid) < hexagon.mid_w / 2.0 - EPS:
            plan.warnings.append(
                f"the flat faces ({2 * min(l_mid, r_mid):.0f} mm across at the axis) are "
                f"narrower than the knut neck ({hexagon.mid_w:.0f} mm); Bjork 2021: the sides "
                "of a hewn log cannot be narrower than the hexagon's middle points"
            )
    gap = max(0.0, float(notch_gap))
    if gap > EPS and notch_type != NOTCH_NONE and gap > 0.5 * saddle_uncut(Hp, H):
        plan.warnings.append(
            f"notch gap {gap:g} mm is more than half the wood left at the corner "
            f"({saddle_uncut(Hp, H):.0f} mm); the joint will be loose"
        )

    # Corner notches.
    for c in layout.corners:
        c.notch = notch_type
        if notch_type == NOTCH_NONE:
            continue
        wa, wb = layout.walls[c.wall_in], layout.walls[c.wall_out]
        conflict = False
        short = None

        def span(log: Log, other: Log, margin: float) -> Tuple[float, float]:
            reach = notch_half_extent(2 * log.half_width, 2 * other.half_width,
                                      c.angle_deg) + margin
            sc = _axis_param(log, c.point)
            return max(0.0, sc - reach), min(log.length, sc + reach)

        if hexagon is not None:
            # Every log through the corner is shaped to the hexagonal neck over
            # the crossing log's footprint.
            for w_self, w_cross in ((wa, wb), (wb, wa)):
                other = w_cross.logs[0]
                cross_top = max(q.top for q in w_cross.logs)
                for lg in w_self.logs:
                    if lg.gable and lg.bottom >= cross_top - EPS:
                        continue  # gable course above the crossing wall
                    s0, s1 = span(lg, other, 0.0)
                    remove(key(lg), Neck(c.index, s0, s1, hexagon))
        dove = notch_type in DOVETAILS
        tee_dove = False
        if dove and c.kind == "tee":
            if params.tee_joint == TEE_BLIND:
                # Dovetailed blind notch (ILBA 3.C commentary: the first
                # recommended way to make a blind notch resist separation).
                tee_dove = True
            else:
                plan.warnings.append(
                    f"junction {c.index}: a dovetail cannot pass through the other wall; "
                    "the interior wall is joined by shape instead (TeeJoint Blind gives a "
                    "dovetailed blind notch)")
                dove = False
        sin_c = abs(math.sin(math.radians(c.angle_deg)))
        if dove and sin_c < MIN_DOVETAIL_SIN - EPS:
            plan.warnings.append(
                f"corner {c.index}: dovetails are built for corners between 30 and 150 "
                f"degrees (this one turns {c.angle_deg:.1f}); cut by shape instead"
            )
            dove = False
        tee_dove = tee_dove and dove
        if dove and not tee_dove and sin_c < 1 - 1e-9:
            plan.warnings.append(
                f"corner {c.index}: skewed dovetail ({abs(c.angle_deg):.1f} degrees); log "
                "ends are square, so one end corner stands proud of the crossing wall face")
        if dove and wa.logs and wb.logs:
            # Steepest drop of the plane across the footprint must stay inside
            # the H/2 overlap band (H/4 either side of the meeting level).
            w = max(wa.logs[0].half_width, wb.logs[0].half_width) / max(sin_c, 1e-6)
            drop = dove_t * w * (2 if notch_type == NOTCH_DOVETAIL else 1)
            band = (min(wa.logs[0].section.height, wb.logs[0].section.height) - H / 2) / 2
            if drop > band + EPS:
                plan.warnings.append(
                    f"corner {c.index}: dovetail slope drops {drop:.0f} mm across the "
                    f"corner, more than the {band:.0f} mm the crossing overlap allows; "
                    "the joint will flatten out at its edges (use a smaller slope)"
                )
        for la in wa.logs:
            for lb in wb.logs:
                if abs(la.z - lb.z) <= EPS:
                    conflict = True
                    continue
                lo, up = (la, lb) if la.z < lb.z else (lb, la)
                if not _overlap(lo, up):
                    continue
                s0, s1 = span(lo, up, _SADDLE_MARGIN * lo.section.bound * 2)
                if tee_dove:
                    # Half dovetail on the interior log's end, which stops at the
                    # host axis. Interior over host: the meeting plane falls
                    # towards the interior log's end (its tail widens towards
                    # the end, as the half dovetail's underside); host over
                    # interior: flat. The host's footprint is exactly the
                    # interior log's width, so it keeps no hidden pocket.
                    interior_up = up.wall == c.wall_in
                    host, inner = (lo, up) if interior_up else (up, lo)
                    e_in = _outward(inner, c)
                    hx, hy = host.end[0] - host.start[0], host.end[1] - host.start[1]
                    hl = math.hypot(hx, hy)
                    e_h = (hx / hl, hy / hl)
                    w_h, w_i = host.half_width, inner.half_width
                    m = 0.25 * max(w_h, w_i)
                    z_m = 0.5 * (lo.z + up.z)
                    sc = _axis_param(lo, c.point)
                    if interior_up:
                        e_lo, e_up, ta, tb = e_h, e_in, 0.0, dove_t
                        a0, a1, b0, b1 = -w_i, w_i, -w_h - m, 0.0
                        f0, f1 = sc - w_i, sc + w_i
                    else:
                        e_lo, e_up, ta, tb = e_in, e_h, 0.0, 0.0
                        a0, a1, b0, b1 = -w_h - m, 0.0, -w_i - m, w_i + m
                        dx, dy = lo.end[0] - lo.start[0], lo.end[1] - lo.start[1]
                        sgn = 1.0 if e_lo[0] * dx + e_lo[1] * dy > 0 else -1.0
                        f0, f1 = sorted((sc + sgn * a0, sc + sgn * a1))
                    remove(key(lo), PlaneHak(key(up), c.index, c.point, e_lo, e_up,
                                             z_m - gap / 2, ta, tb, a0, a1, b0, b1,
                                             max(0.0, f0), min(lo.length, f1), gap))
                    add(Cut(notch_type, key(up), key(lo), s0, s1, c.index))
                    continue
                if dove:
                    e_lo = _outward(lo, c)
                    e_up = _outward(up, c)
                    w_lo, w_up = lo.half_width, up.half_width
                    m = 0.25 * max(w_lo, w_up)
                    full = notch_type == NOTCH_DOVETAIL
                    # Footprint: along the lower log from the upper log's inner
                    # face to past its (flush) end; across, the lower log's width.
                    # On a skewed corner the bands are w / sin(angle) wide in
                    # these oblique coordinates; the footprint then stops at the
                    # upper log's outer face (no margin), so the lower log's
                    # proud end corner keeps its full section.
                    a0 = -w_up / sin_c
                    a1 = w_up / sin_c + (m if sin_c > 1 - 1e-9 else 0.0)
                    b0, b1 = -w_lo / sin_c - m, w_lo / sin_c + m
                    sc = _axis_param(lo, c.point)
                    sgn = 1.0 if e_lo[0] * (lo.end[0] - lo.start[0]) + \
                        e_lo[1] * (lo.end[1] - lo.start[1]) > 0 else -1.0
                    f0, f1 = sorted((sc + sgn * a0, sc + sgn * a1))
                    z_m = 0.5 * (lo.z + up.z)
                    remove(key(lo), PlaneHak(key(up), c.index, c.point, e_lo, e_up,
                                             z_m - gap / 2, dove_t if full else 0.0, dove_t,
                                             a0, a1, b0, b1, max(0.0, f0), min(lo.length, f1),
                                             gap))
                    add(Cut(notch_type, key(up), key(lo), s0, s1, c.index))
                    continue
                if hexagon is not None:
                    u0, u1 = span(up, lo, 0.0)
                    f0, f1 = span(lo, up, 0.0)
                    z_m = 0.5 * (lo.z + up.z)
                    remove(key(lo), TopHak(key(up), c.index, z_m - gap / 2, u0, u1, f0, f1,
                                           hexagon, z_m + gap / 2 if gap > EPS else None))
                    if d_inhak > 0:
                        # Inhak band across the lower log, on its inner side, as a
                        # range along the upper log's axis (b outward from the corner).
                        e_up = _outward(up, c)
                        uc = _axis_param(up, c.point)
                        dx, dy = up.end[0] - up.start[0], up.end[1] - up.start[1]
                        sg = 1.0 if e_up[0] * dx + e_up[1] * dy > 0 else -1.0
                        q = hexagon.mid_w / 4.0

                        def urange(b0, b1):
                            a, b = sorted((uc + sg * b0, uc + sg * b1))
                            return max(a, u0), min(b, u1)

                        far = -(lo.half_width + 10.0)
                        ui0, ui1 = urange(far, -q + gap / 2)
                        ut = urange(far, -q - gap / 2) if gap > EPS else None
                        remove(key(lo), TopHak(key(up), c.index, z_m - d_inhak - gap / 2,
                                               ui0, ui1, f0, f1, hexagon,
                                               z_m - d_inhak + gap / 2 if gap > EPS else None,
                                               ut))
                    add(Cut(notch_type, key(up), key(lo), s0, s1, c.index))
                    continue
                if hup > 0:
                    u0, u1 = span(up, lo, _SADDLE_MARGIN * up.section.bound * 2)
                    f0, f1 = span(lo, up, 0.0)
                    z_m = lo.top - hup
                    z_lo = max(z_m - gap / 2, up.bottom)
                    remove(key(lo), TopHak(key(up), c.index, z_lo, u0, u1, f0, f1, None,
                                           z_m + gap / 2 if gap > EPS else None))
                    add(Cut(NOTCH_SADDLE, key(up), key(lo), s0, s1, c.index))
                else:
                    add(Cut(NOTCH_SADDLE, key(up), key(lo), s0, s1, c.index, gap))
        if conflict:
            plan.warnings.append(
                f"corner {c.index}: walls {c.wall_in} and {c.wall_out} have logs at the "
                "same elevation; those crossings are not notched and still overlap"
            )
        # ILBA minimum extension past the notch edge, for each wall's logs.
        if c.kind == "tee":
            at_end = bool(wa.logs) and wa.logs[0].end_corner == c.index
            pairs = [] if params.tee_joint == TEE_BLIND else [
                (wa, wb, wa.projection_end if at_end else wa.projection_start)]
        else:
            pairs = [(wa, wb, wa.projection_end), (wb, wa, wb.projection_start)]
        for w_self, w_cross, proj in pairs:
            if params.flush_corners:
                continue  # ILBA 2.E.2 exempts dovetails (flush corners)
            w = 2 * w_self.logs[0].half_width if w_self.logs else params.diameter
            ext = extension_past_notch(proj, w, w, c.angle_deg)
            if ext < ILBA_MIN_EXTENSION - EPS:
                short = ext if short is None else min(short, ext)
        if short is not None:
            plan.warnings.append(
                f"corner {c.index}: log extension past the notch edge is {short:.0f} mm, "
                f"below ILBA's minimum of {ILBA_MIN_EXTENSION:.0f} mm "
                "(increase the projection)"
            )
    if layout.roof is not None:
        _plan_roof_cuts(layout, plan)
    _plan_member_cuts(layout, plan)
    for op in openings:
        _plan_opening(layout, plan, resolve_opening(layout, op))
    return plan


def _plan_member_cuts(layout: Layout, plan: NotchPlan) -> None:
    """Every wall log a member passes through loses the member's shape."""
    from .members import member_hits_log

    ms = list(getattr(layout, "members", []) or [])
    if layout.roof is not None:
        ms += list(layout.roof.deck)
    if not ms:
        return
    bearing = {int(i) for i in (layout.params.beam_walls or ())}
    odd = set()
    gables = set(layout.roof.gable_walls) | set(layout.roof.interior_gables) \
        if layout.roof is not None else set()
    for m in ms:
        for lg in layout.logs:
            # Gable wall logs are cut to the roof planes, below the deck.
            if m.kind in ("rafter", "board", "ridge board") and lg.wall in gables:
                continue
            if member_hits_log(m, lg):
                plan.removals.setdefault(key(lg), []).append(MemberCut(m))
                if m.kind in ("joist", "ceiling beam") and lg.wall not in bearing:
                    odd.add((m.kind, lg.wall))
    for kind, w in sorted(odd):
        plan.warnings.append(f"{kind}s pass through wall {w}, which is not a bearing wall; "
                             "its logs are cut around them")


def _plan_roof_cuts(layout: Layout, plan: NotchPlan) -> None:
    """Gable logs cut to the roof planes and notched around the purlins.

    Purlins are tools only (never cut): every gable log that overlaps one
    loses the purlin's shape, which keeps the purlin whole and both in
    contact and interference free by the same rule as every other cut.
    """
    from .roof import roof_low_along

    roof = layout.roof
    for g, gp in roof.gable_planes.items():
        for lg in layout.walls[g].logs:
            for p in gp:
                if lg.top > roof_low_along(lg, p) + EPS:
                    plan.removals.setdefault(key(lg), []).append(
                        RoofCut(p.point, p.normal, p.z0, p.slope, -1.0, lg.length + 1.0))
    for pu in roof.purlins:
        px0, py0 = pu.start[0], pu.start[1]
        ux, uy = pu.end[0] - px0, pu.end[1] - py0
        L = math.hypot(ux, uy)
        ux, uy = ux / L, uy / L
        for g in list(roof.gable_walls) + list(getattr(roof, "interior_gables", [])):
            wall = layout.walls[g]
            wx, wy = wall.direction
            den = ux * wy - uy * wx
            if abs(den) < 1e-9:
                continue
            ax, ay = wall.start[0] - px0, wall.start[1] - py0
            t = (ax * wy - ay * wx) / den  # along the purlin to the gable axis
            ang = math.degrees(math.asin(min(1.0, abs(den))))
            if roof.neck is not None and wall.logs:
                # Squared neck through the gable (Sjömar 1988 Fig. 98 C):
                # over the gable's thickness along the purlin.
                half = wall.logs[0].half_width / max(abs(den), 1e-6)
                B, H2 = roof.neck
                top = roof.neck_top if getattr(roof, "neck_top", None) else B
                plan.removals.setdefault(key(pu), []).append(
                    Neck(-1, t - half, t + half, Hexagon(top, B, H2 / 2.0)))
            # Through the gable only the neck remains of the purlin.
            p_lo, p_hi = pu.bottom, pu.top
            if roof.neck is not None:
                p_lo, p_hi = pu.z - roof.neck[1] / 2.0, pu.z + roof.neck[1] / 2.0
            for lg in wall.logs:
                if lg.top > p_lo + EPS and p_hi > lg.bottom + EPS:
                    reach = notch_half_extent(pu.diameter, 2 * lg.half_width, ang) + \
                        _SADDLE_MARGIN * pu.diameter
                    plan.cuts.setdefault(key(lg), []).append(
                        Cut("purlin", key(lg), key(pu), max(0.0, t - reach),
                            min(L, t + reach)))


def opening_bucks(layout: Layout, op: Opening):
    """Buck (T-beitski) solids for an opening, as (plan polygon, z0, z1).

    One per jamb: a flange ``op.buck`` thick lining the jamb face across the
    wall's plan width, plus a comb in the jamb slot when the opening has one
    (KNL-002 7.3: T-beitski comb at least 1/4 of the wall thickness and
    45 x 45 mm; Gott: 2 by 4 splines in 1 1/2 x 4 in slots). They run from
    the sill to the frame height, so the settling space above stays open
    (KNL-002 7.3: "Beitski må monteres med tilstrekkelig synkemonn"). Both
    lie inside wood the logs gave up, so they cannot overlap any log.
    """
    op = resolve_opening(layout, op)
    if op.buck <= 0 or not 0 <= op.wall < len(layout.walls):
        return []
    wall = layout.walls[op.wall]
    if not wall.logs:
        return []
    ux, uy = wall.direction
    nx, ny = -uy, ux
    W = wall.logs[0].half_width
    hw = op.slot_width / 2.0 if op.slot_width > 0 and op.slot_depth > 0 else 0.0
    dep = op.slot_depth if hw > 0 else 0.0
    z0 = layout.params.base + op.sill
    z1 = z0 + op.height
    out = []
    for a, sgn in ((op.offset, 1.0), (op.offset + op.width, -1.0)):
        # (s, u) outline: flange from the jamb face into the opening, comb
        # from the jamb face into the log ends.
        f = a + sgn * op.buck
        pts = [(a, -W), (f, -W), (f, W), (a, W)]
        if hw > 0:
            c = a - sgn * dep
            pts = [(a, -W), (f, -W), (f, W), (a, W), (a, hw), (c, hw), (c, -hw), (a, -hw)]
        if sgn < 0:
            pts = list(reversed(pts))
        poly = [(wall.start[0] + s_ * ux + u * nx, wall.start[1] + s_ * uy + u * ny)
                for s_, u in pts]
        out.append((poly, z0, z1))
    return out


def _plan_opening(layout: Layout, plan: NotchPlan, op: Opening) -> None:
    label = op.name or f"opening in wall {op.wall}"
    if not 0 <= op.wall < len(layout.walls):
        plan.warnings.append(f"{label}: wall {op.wall} does not exist; ignored")
        return
    if op.width <= 0 or op.height <= 0:
        plan.warnings.append(f"{label}: width and height must be positive; ignored")
        return
    plan.warnings.extend(op.notes)
    wall = layout.walls[op.wall]
    base = layout.params.base
    a0, a1 = op.offset, op.offset + op.width
    z0, z1 = base + op.sill, base + op.sill + op.cut_height
    rate = layout.params.settling_allowance
    need = rate / 100.0 * op.height
    if rate > 0 and op.settling < need - 0.5:
        plan.warnings.append(
            f"{label}: settling space {op.settling:.0f} mm is below {rate:g} % of the "
            f"{op.height:.0f} mm frame height ({need:.0f} mm; ILBA 5.A: 6 % for green logs, "
            "Fokus på tre 44 / KNL-002: 2.5 to 3 % for logs dried to about 20 %)")
    if op.buck > 0 and 2 * op.buck >= op.width - EPS:
        plan.warnings.append(f"{label}: bucks {op.buck:g} mm each leave no clear opening")
    if a0 < 0 or a1 > wall.axis_length:
        plan.warnings.append(
            f"{label}: runs past the wall axis (0 to {wall.axis_length:.0f} mm)")
    # ILBA 5.F clearance from any intersecting wall's centreline.
    need = ILBA_OPENING_CLEARANCE + layout.params.diameter / 2.0
    ends = [0.0 if wall.logs and wall.logs[0].start_corner is not None else None,
            wall.axis_length if wall.logs and wall.logs[0].end_corner is not None else None]
    ends += list(getattr(wall, "junctions", []))
    close = [e for e in ends if e is not None
             and (min(abs(a0 - e), abs(a1 - e)) < need - EPS or a0 < e < a1)]
    if close:
        plan.warnings.append(
            f"{label}: closer than ILBA's 25.4 cm + D/2 = {need:.0f} mm to an intersecting "
            "wall's centreline (5.F)")
    if z1 > wall.top + EPS or z0 < base - EPS:
        plan.warnings.append(f"{label}: extends above the wall top or below its base")
    elif not any(lg.bottom >= z1 - EPS for lg in wall.logs if not lg.gable):
        plan.warnings.append(
            f"{label}: no whole log is left above the opening (its head is at "
            f"{z1 - base:.0f} mm, the top log starts lower); the wall is cut to its top")
    hw = op.slot_width / 2.0
    for lg in wall.logs:
        if lg.top <= z0 + EPS or lg.bottom >= z1 - EPS:
            continue
        # axis parameter of the wall start point on this log (its projection)
        s_w = _axis_param(lg, wall.start)
        s0, s1 = s_w + a0, s_w + a1
        v0, v1 = z0 - lg.z, z1 - lg.z
        k = key(lg)
        # K3-Cottage "Minimum residue of sawcut": a log the opening would
        # leave thinner than that is cut through instead.
        for res, where in ((z0 - lg.bottom, "below"), (lg.top - z1, "above")):
            if 0 < res < MIN_RESIDUE - EPS:
                plan.warnings.append(
                    f"{label}: log {lg.course} would keep only {res:.0f} mm {where} the "
                    f"opening (< {MIN_RESIDUE:.0f} mm); cut through instead. Put the sill "
                    "and head on course lines to avoid it")
                if where == "below":
                    v0 = lg.bottom - lg.z - 1.0
                else:
                    v1 = lg.top - lg.z + 1.0
        plan.removals.setdefault(k, []).append(BoxCut(s0, s1, v0, v1))
        if op.slot_width > 0 and op.slot_depth > 0:
            for sa, sb in ((s0 - op.slot_depth, s0), (s1, s1 + op.slot_depth)):
                plan.removals[k].append(BoxCut(sa, sb, v0, v1, -hw, hw, "slot"))
