"""Stacked log wall layout: pure Python, no FreeCAD import.

Given a floor plan (wall axis polyline, closed or open) and log parameters,
compute every log of every wall: its axis segment in 3D, its elevation, and
whether it is cut flat (the bottom half log). The FreeCAD layer turns these
records into solids; tests exercise this module with plain pytest.

Conventions (millimetres, Z up):

* Plan points are the wall axis crossings (the log centre lines seen from
  above), the same reference points K3-Cottage uses for its walls.
* ``base`` is the elevation of the foundation / sill plane. Every log is
  clipped at ``base``, so a log whose axis sits lower than ``D/2`` above it
  becomes a flat-bottomed "half log".
* Log ``k`` of a wall has its axis at ``base + D/2 + (k - s/2) * H`` where
  ``D`` is the log diameter, ``H`` the course height and ``s`` is 1 for a
  wall that starts with a half log and 0 otherwise. Walls meeting at a
  corner therefore sit half a course apart, which is what lets their logs
  cross over one another.
* Every wall gets the same number of logs. Walls that start with a half log
  end half a course lower than the walls that start with a whole log.

Corner notches and lateral grooves are planned in ``notches.py`` from these
records (``Corner.notch`` holds the chosen type). Each log carries its
cross-section (:class:`Section`, from the :class:`Profile`), so nothing
downstream assumes a round log: ``D/2`` above is the profile's extent
below its axis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

Point2 = Tuple[float, float]
Point3 = Tuple[float, float, float]

#: Default corner projection as a multiple of log diameter. K3-Cottage
#: (User Guide v7.2, "Wall Parameters Tab") shows a projection "recommended
#: by the State Union Standard (GOST) and equal to 1.4 of width of the main
#: material of the project".
DEFAULT_PROJECTION_FACTOR = 1.4

#: ILBA Log Building Standards (2000), 2.E.2: log extensions at least 23 cm,
#: "measured from the edge of the notch to the end of the log overhang".
ILBA_MIN_EXTENSION = 230.0

#: Default course height for the default 250 mm log. ILBA's groove rules
#: bound it for equal round logs: 2.D.4 (width at most 3/8 D) needs
#: ``H >= D sqrt(1 - (3/8)^2) = 0.927 D`` (231.8 mm), 2.D.3 (width at least
#: 63 mm) needs ``H <= sqrt(D^2 - 63^2)`` (241.9 mm), 2.D.6 (depth at most
#: D/4) and 3.B.4 (H/2 uncut at least D/3) are then met with room to spare.
#: 235 mm sits inside that window with margin on both sides: groove 85 mm
#: wide, 15 mm deep.
DEFAULT_DIAMETER = 250.0
DEFAULT_COURSE_HEIGHT = 235.0

#: How the projection past a corner is chosen.
#: ``ilba``: the shortest projection that meets ILBA 2.E.2 at that corner,
#: i.e. the notch footprint reach plus 230 mm (``D/2 + 230`` at 90 degrees).
#: ``factor``: ``projection_factor * D`` (K3-Cottage/GOST style, 1.4 D).
#: ``fixed``: ``projection`` as given.
PROJECTION_ILBA = "ilba"
PROJECTION_FACTOR = "factor"
PROJECTION_FIXED = "fixed"
PROJECTION_MODES = (PROJECTION_ILBA, PROJECTION_FACTOR, PROJECTION_FIXED)

EPS = 1e-9

TEE_THROUGH = "through"
TEE_BLIND = "blind"
#: Distance within which an interior wall's end counts as lying on a wall axis.
TEE_TOL = 1.0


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


class LayoutError(ValueError):
    """Raised for input that cannot produce a log layout at all."""


PROFILE_ROUND = "round"
PROFILE_DLOG = "dlog"
PROFILE_TWO_SIDED = "two_sided"
PROFILE_SQUARE = "square"
PROFILE_KINDS = (PROFILE_ROUND, PROFILE_DLOG, PROFILE_TWO_SIDED, PROFILE_SQUARE)
#: Profiles with flat vertical faces on both sides (inside and outside).
FLAT_SIDED = (PROFILE_TWO_SIDED, PROFILE_SQUARE)

#: Interior wall sections. A D-log has its flat face on the inside of an
#: outer wall, but both faces of an interior wall are inside faces, so by
#: default interior walls of a D-log house are sawn flat on both sides to the
#: same wall thickness (``profile_width``, centred on the axis: a "round on
#: two sides" section). ``INTERIOR_SAME`` keeps the outer walls' section (the
#: behaviour before 2026-11-29). Other profiles are symmetric, so both give
#: the same section for them.
INTERIOR_FLAT_BOTH = "flat_both"
INTERIOR_SAME = "same"

#: Default sawn/hewn width between the flat faces of a two-sided or square
#: log, and from the round outside to the flat inside of a D-log, for the
#: default 250 mm log. K3-Cottage's Swedish Cope example is 200 wide from a
#: 300 log; 200 from 250 leaves the faces well clear of the groove edges.
DEFAULT_PROFILE_WIDTH = 200.0

INF = math.inf

#: Sill (Swedish *syll*, the lowest course). Sjömar 1988 p. 82: "När den
#: ursprungliga syllen finns kvar är den grövre än övrigt väggtimmer och ofta
#: trapetshuggen" (thicker than the wall logs and often hewn to a
#: trapezoid, Fig. 42). ``SILL_SAME``: the sill is an ordinary log (the
#: behaviour before 2026-11-29); ``SILL_ROUND``: a thicker round log;
#: ``SILL_TRAPEZOID``: hewn flat underneath (*stånda*: "Planhugga syllens
#: undersida", Sjömar's glossary) with sides leaning in, top left round.
SILL_SAME = "same"
SILL_ROUND = "round"
SILL_TRAPEZOID = "trapezoid"
SILL_KINDS = (SILL_SAME, SILL_ROUND, SILL_TRAPEZOID)
#: Sill diameter as a multiple of the log diameter when not given: no
#: source gives a number; about 1.2 read off Sjömar Fig. 42 C by eye (sill
#: about 70 wide against a 60 wide log above it).
DEFAULT_SILL_FACTOR = 1.2
#: A hewn sill loses wood to its flat faces, so it is cut from a bigger log
#: (chosen: 1.4 D, so its flat underside is wider than the wall logs).
DEFAULT_TRAPEZOID_SILL_FACTOR = 1.4
#: Trapezoid sill defaults as fractions of the sill diameter (chosen, read
#: off Sjömar Fig. 42 A and C by eye): height 0.8 (underside hewn flat by
#: 0.2, where the log is 0.8 wide), bottom width 0.75 (just inside that),
#: top width 0.5 (measured at the section's top; the round top of the log
#: trims the upper corners).
SILL_HEIGHT_FACTOR = 0.8
SILL_BOTTOM_FACTOR = 0.75
SILL_TOP_FACTOR = 0.5


def sill_section(kind: str, diameter: float, height: float = 0.0, bottom_width: float = 0.0,
                 top_width: float = 0.0) -> Optional[Section]:
    """The sill's section (None for ``SILL_SAME``)."""
    if kind == SILL_SAME:
        return None
    if kind not in SILL_KINDS:
        raise LayoutError(f"unknown sill kind {kind!r}")
    R = diameter / 2.0
    if kind == SILL_ROUND:
        return Section(PROFILE_ROUND, R)
    hs = height or SILL_HEIGHT_FACTOR * diameter
    wb = bottom_width or SILL_BOTTOM_FACTOR * diameter
    wt = top_width or SILL_TOP_FACTOR * diameter
    if not 0 < hs <= diameter:
        raise LayoutError(f"sill height {hs:g} must be between 0 and the sill diameter")
    if wb <= 0 or wt <= 0:
        raise LayoutError("sill widths must be positive")
    below = hs - R  # flat underside, measured from the axis
    t = (wb - wt) / (2.0 * hs)
    half = wb / 2.0 - t * below  # half width at the axis
    return Section("sill", R, half, half, INF, below, t)


@dataclass(frozen=True)
class Section:
    """A log cross-section: a circle clipped by a box, in the log's own frame.

    Lateral coordinate ``u`` points to the left of the log's direction,
    vertical ``v`` up, both relative to the axis. The wood is the disc of
    ``radius`` (no disc when None) intersected with the box
    ``-right <= u <= left``, ``-bottom <= v <= top`` (``INF`` = unclipped).
    Every profile is one of these: round (disc only), D-log (disc with one
    side cut flat), round on two sides (disc between two flat faces),
    square/hewn (box, or box within the disc when the wane is kept).
    """

    kind: str
    radius: Optional[float]
    left: float = INF
    right: float = INF
    top: float = INF
    bottom: float = INF
    #: Side faces lean in going up (a trapezoid, the hewn sill of Sjömar
    #: 1988 Fig. 42): at height ``v`` the box reaches ``left - taper * v``
    #: and ``right - taper * v``, so ``left``/``right`` are the half widths
    #: at the axis. 0 = vertical faces.
    taper: float = 0.0

    def _r(self) -> float:
        return INF if self.radius is None else self.radius

    @property
    def is_round(self) -> bool:
        """A plain full circle (the fast cylinder path in the geometry)."""
        return self.radius is not None and self.taper == 0.0 and all(
            x >= self.radius for x in (self.left, self.right, self.top, self.bottom))

    def _max_lateral(self, side: float) -> float:
        """Largest extent on one side (``side`` = left or right at the axis)."""
        r = self._r()
        if self.taper == 0.0:
            return min(r, side)
        lo, hi = -self.below, self.above

        def f(v):
            c = math.sqrt(max(r * r - v * v, 0.0)) if r < INF else INF
            return min(c, side - self.taper * v)

        # min of a concave circle and a line: concave, so ternary search.
        for _ in range(200):
            m1, m2 = lo + (hi - lo) / 3.0, hi - (hi - lo) / 3.0
            if f(m1) < f(m2):
                lo = m1
            else:
                hi = m2
        return max(f(lo), f(-self.below), f(self.above))

    @property
    def above(self) -> float:
        """Extent above the axis."""
        return min(self._r(), self.top)

    @property
    def below(self) -> float:
        """Extent below the axis."""
        return min(self._r(), self.bottom)

    @property
    def height(self) -> float:
        return self.above + self.below

    @property
    def u_left(self) -> float:
        return self._max_lateral(self.left)

    @property
    def u_right(self) -> float:
        return self._max_lateral(self.right)

    @property
    def half_width(self) -> float:
        """Largest lateral extent either side of the axis."""
        return max(self.u_left, self.u_right)

    @property
    def width(self) -> float:
        return self.u_left + self.u_right

    @property
    def bound(self) -> float:
        """Half size of a square that surely holds the section."""
        return max(self.above, self.below, self.u_left, self.u_right)

    def lateral_at(self, v: float) -> Tuple[float, float]:
        """(left, right) extents of the wood at height ``v``; (0, 0) outside."""
        if v > self.above + EPS or v < -self.below - EPS:
            return (0.0, 0.0)
        r = self._r()
        c = math.sqrt(max(r * r - v * v, 0.0)) if r < INF else INF
        t = self.taper * v
        return (max(0.0, min(c, self.left - t)), max(0.0, min(c, self.right - t)))

    @property
    def flat_sides(self) -> bool:
        """Flat faces on both sides (vertical, or leaning in with a taper)."""
        r = self._r()
        return (self.left < r and self.right < r) or self.taper != 0.0

    @property
    def flat_top(self) -> bool:
        return self.top < self._r()

    @property
    def flat_bottom(self) -> bool:
        return self.bottom < self._r()

    def mirrored(self) -> "Section":
        return Section(self.kind, self.radius, self.right, self.left, self.top, self.bottom,
                       self.taper)


@dataclass(frozen=True)
class Profile:
    """A log profile (K3-Cottage profile catalog, cadwork log profiles).

    * ``round``: round log of ``diameter`` (K3 "round log").
    * ``dlog``: D-log, round outside, sawn flat on the inside; ``width``
      runs from the round outside to the flat inside face.
    * ``two_sided``: round on two sides, sawn or hewn flat inside and out to
      ``width``, round top and bottom (K3 "Swedish Cope square log",
      Bjork's "bilat timmer").
    * ``square``: square or broad-axe hewn timber, ``width`` x ``height``
      (``height`` None: the course height, so courses sit flat on flat).
      ``wane`` keeps the log's round corners where the hewn faces do not
      reach them (box within a disc of ``diameter``).
    """

    kind: str = PROFILE_ROUND
    diameter: float = DEFAULT_DIAMETER
    width: Optional[float] = None
    height: Optional[float] = None
    wane: bool = False

    def section(self, course_height: float, inside_left: bool = True) -> Section:
        R = self.diameter / 2.0
        W = self.width if self.width is not None else DEFAULT_PROFILE_WIDTH
        if self.kind == PROFILE_ROUND:
            return Section(self.kind, R)
        if self.kind == PROFILE_TWO_SIDED:
            return Section(self.kind, R, W / 2.0, W / 2.0)
        if self.kind == PROFILE_DLOG:
            flat = W - R  # inside face, measured from the axis
            s = Section(self.kind, R, flat, INF)
            return s if inside_left else s.mirrored()
        if self.kind == PROFILE_SQUARE:
            h = self.height if self.height is not None else course_height
            return Section(self.kind, R if self.wane else None, W / 2.0, W / 2.0,
                           h / 2.0, h / 2.0)
        raise LayoutError(f"unknown profile kind {self.kind!r}")

    def interior_section(self, course_height: float, inside_left: bool = True,
                         mode: str = INTERIOR_FLAT_BOTH) -> Section:
        """Section for interior walls (see ``INTERIOR_FLAT_BOTH``)."""
        if self.kind == PROFILE_DLOG and mode == INTERIOR_FLAT_BOTH:
            W = self.width if self.width is not None else DEFAULT_PROFILE_WIDTH
            return Section(PROFILE_TWO_SIDED, self.diameter / 2.0, W / 2.0, W / 2.0)
        return self.section(course_height, inside_left)

    def check(self, course_height: float) -> List[str]:
        """Problems that make the profile impossible (raised) or odd (returned)."""
        R = self.diameter / 2.0
        W = self.width if self.width is not None else DEFAULT_PROFILE_WIDTH
        out: List[str] = []
        if self.kind == PROFILE_TWO_SIDED and not 0 < W < self.diameter:
            raise LayoutError(f"two-sided width {W:g} must be between 0 and the diameter")
        if self.kind == PROFILE_DLOG and not R < W < self.diameter:
            raise LayoutError(
                f"D-log width {W:g} must be between the radius {R:g} and the diameter")
        if self.kind == PROFILE_SQUARE:
            h = self.height if self.height is not None else course_height
            if W <= 0 or h <= 0:
                raise LayoutError("square profile width and height must be positive")
            if self.wane and (W / 2) ** 2 + (h / 2) ** 2 <= R * R:
                out.append(
                    f"square profile {W:g} x {h:g} fits inside the {self.diameter:g} log: "
                    "no wane left")
        return out


#: Kept for scripts written against step 1/2.
def RoundProfile(diameter: float) -> Profile:  # noqa: N802
    return Profile(PROFILE_ROUND, diameter)


@dataclass
class LogParams:
    """Parameters shared by every wall of a wall set."""

    diameter: float = DEFAULT_DIAMETER
    #: Vertical distance between successive log axes in one wall (K3's HRow,
    #: Vertex's "net height"). Smaller than the diameter in a scribe-fit wall,
    #: because each log is grooved to sit down over the one below.
    course_height: float = DEFAULT_COURSE_HEIGHT
    #: Logs per wall. Ignored when ``wall_height`` is given.
    log_count: Optional[int] = 12
    #: Target wall height above ``base``. When set, the log count is the
    #: largest one whose tallest wall does not exceed it.
    wall_height: Optional[float] = None
    #: Whether wall 0 starts with a half log. Walls then alternate.
    half_log_first: bool = False
    #: Explicit set of wall indices that start with a half log. Overrides the
    #: alternation from ``half_log_first`` when given.
    half_log_walls: Optional[Sequence[int]] = None
    #: How far logs run past a corner axis crossing. Giving a value selects
    #: ``PROJECTION_FIXED`` regardless of ``projection_mode``.
    projection: Optional[float] = None
    #: ``PROJECTION_ILBA`` (default), ``PROJECTION_FACTOR`` or
    #: ``PROJECTION_FIXED`` (then ``projection`` must be given).
    projection_mode: str = PROJECTION_ILBA
    #: Multiple of the diameter used in ``PROJECTION_FACTOR`` mode.
    projection_factor: float = DEFAULT_PROJECTION_FACTOR
    base: float = 0.0
    #: ``PROFILE_ROUND``, ``PROFILE_DLOG``, ``PROFILE_TWO_SIDED`` or
    #: ``PROFILE_SQUARE``; see :class:`Profile`.
    profile_kind: str = PROFILE_ROUND
    #: Flat-to-flat width (two-sided, square) or round-to-flat width (D-log).
    profile_width: Optional[float] = None
    #: Square only: profile height (None = course height).
    profile_height: Optional[float] = None
    #: Square only: keep the round corners of a log of ``diameter``.
    wane: bool = False
    #: Which side of each wall is the inside (D-log flat face). None: for a
    #: closed plan from its orientation, for an open plan the left side.
    inside_left: Optional[bool] = None
    #: Log ends stop flush with the crossing wall's outer face (dovetail
    #: corners have no projection) instead of following ``projection_mode``.
    flush_corners: bool = False
    #: How interior walls end at a T-junction: ``TEE_THROUGH`` (through the
    #: other wall, projecting outside like a corner) or ``TEE_BLIND`` (the
    #: logs stop at the other wall's axis, a blind notch).
    tee_joint: str = "through"
    #: Interior wall section: ``INTERIOR_FLAT_BOTH`` or ``INTERIOR_SAME``.
    interior_section: str = INTERIOR_FLAT_BOTH
    #: Gable roof: indices of the outer walls that carry a log gable (empty:
    #: no roof). Their neighbours at both ends are the eaves walls.
    gable_walls: Sequence[int] = ()
    roof_pitch: float = 27.0
    #: Purlins project this far past the gable's outer face.
    gable_overhang: float = 500.0
    #: Roof surface reaches this far past the eaves wall's outer face
    #: (Sjömar 1988 p. 163: "taksprånget 40-50 cm").
    eaves_overhang: float = 450.0
    #: Side purlins on each roof side, between the eaves and the ridge
    #: (only when ``purlin_courses`` is 0: evenly spaced).
    purlin_count: int = 1
    #: Side purlins sit in the seams between gable courses, one every this
    #: many courses counted down from the ridge (no.wikipedia Åstak: "som
    #: oftest ... over annenhver stokk"); 0 = ``purlin_count`` evenly spaced.
    purlin_courses: int = 2
    #: Top diameter (Sjömar 1988 Fig. 98: 22-23 cm for a 7-8 m span).
    purlin_diameter: float = 220.0
    ridge_purlin: bool = True
    #: How a purlin passes through the gable: ``"neck"`` (squared neck in a
    #: rectangular cut-out spanning the course seam, Sjömar Fig. 98 C/D),
    #: ``"chamfer"`` (neck chamfered top and bottom, in notches in the round
    #: gable logs above and below, Fig. 98 B) or ``"whole"`` (gable logs
    #: scribed around the whole round purlin).
    purlin_joint: str = "neck"
    #: Interior walls parallel to the gables rise into the roof as gables
    #: (cut to the roof planes, or to the rafters' undersides).
    interior_gables: bool = False
    #: Rafters: also lay roof boards on top of them, along the ridge.
    rafter_boards: bool = False
    #: Squared neck width and height; 0 = 0.5 and 0.6 of the purlin diameter.
    purlin_neck_width: float = 0.0
    purlin_neck_height: float = 0.0
    #: Roof deck: ``"none"``, ``"boards"`` (reistro on the purlins) or
    #: ``"rafters"`` (ås-sparrtak: rafters on the purlins, purlins one
    #: rafter depth below the gable top).
    roof_deck: str = "none"
    board_thickness: float = 35.0
    board_width: float = 150.0
    rafter_width: float = 75.0
    rafter_height: float = 150.0
    rafter_spacing: float = 600.0
    #: Floor joists and ceiling beams span between ``beam_walls`` (two
    #: parallel walls), let in at a course seam of the first of them.
    beam_walls: Sequence[int] = ()
    floor_joists: bool = False
    #: Seam above this course of the bearing wall (0: sill and course 1).
    joist_course: int = 0
    joist_width: float = 150.0
    joist_height: float = 200.0
    joist_spacing: float = 800.0
    #: ``"through"`` (ends flush with the bearing walls' outer faces,
    #: visible outside) or ``"axis"`` (housed to the bearing wall axis).
    joist_ends: str = "through"
    #: ``"housed"`` (square) or ``"dovetail"`` (Jonsson 2021's laxstjärt).
    joist_joint: str = "housed"
    #: Dovetail tail length from the joist end (0: the bearing log's half
    #: width) and its narrowing per side at the neck (one inch, Jonsson).
    joist_tail_length: float = 0.0
    joist_tail_taper: float = 25.4
    ceiling_beams: bool = False
    #: Seam below this many courses from the top of the bearing wall
    #: (1: under the top log, the väggband).
    ceiling_course: int = 1
    ceiling_width: float = 150.0
    ceiling_height: float = 200.0
    ceiling_spacing: float = 800.0
    #: Boards on top of the floor joists / ceiling beams, running across
    #: them (along the first bearing wall) between the walls' inner faces.
    floor_boards: bool = False
    ceiling_boards: bool = False
    floor_board_thickness: float = 35.0
    floor_board_width: float = 150.0
    #: Interior walls parallel to the joists/beams split their bays: the
    #: joists, beams and boards are laid out in each bay between the wall
    #: faces instead of running through the interior wall.
    split_at_interior: bool = False
    #: Ridge boards (*nockbrädor*): one board along the ridge on each roof
    #: face, on top of the deck, mitred at the ridge.
    ridge_boards: bool = False
    ridge_board_width: float = 150.0
    #: Foundation under the walls: ``"none"``, ``"stones"`` (corner stones
    #: under every corner) or ``"wall"`` (a continuous foundation wall).
    foundation: str = "none"
    foundation_height: float = 300.0
    #: The sill's outer face stands this far outside the foundation wall
    #: (Fokus på tre 44: "ca. 30 mm utenfor grunnmuren").
    foundation_setback: float = 30.0
    #: Sill course: ``SILL_SAME``, ``SILL_ROUND`` or ``SILL_TRAPEZOID``.
    sill_kind: str = SILL_SAME
    #: Sill log diameter; 0 = ``DEFAULT_SILL_FACTOR`` (round) or
    #: ``DEFAULT_TRAPEZOID_SILL_FACTOR`` (hewn) x ``diameter``.
    sill_diameter: float = 0.0
    #: Trapezoid sill: section height, bottom and top width (0 = defaults).
    sill_height: float = 0.0
    sill_bottom_width: float = 0.0
    sill_top_width: float = 0.0
    #: Walls that start half a course up (``half_log_start``) begin with a
    #: half sill (*halvsyll*) on the common base plane: True (Sjömar p. 82:
    #: "Idag grundlägger man oftast på jämnhöga grundmurar. Då timrar man in
    #: halvsyllar i tvärväggarna", Fig. 42 F; Andersson 2016 Fig. 4.3/4.4).
    #: False: every sill is a whole log and the half-start walls' sills sit
    #: half a course lower, below the base plane, on a lower foundation
    #: (Sjömar Fig. 42 E: "Syllvarv med undersidan i olika höjd").
    half_sill: bool = True
    #: Settling allowance (percent of an opening's frame height) below
    #: which an opening's settling space is reported; 0 = no check.
    settling_allowance: float = 3.0

    @property
    def profile(self) -> Profile:
        if self.profile_kind not in PROFILE_KINDS:
            raise LayoutError(f"unknown profile kind {self.profile_kind!r}")
        return Profile(self.profile_kind, self.diameter, self.profile_width,
                       self.profile_height, self.wane)

    @property
    def sill(self) -> Optional[Section]:
        """The sill section, or None when the sill is an ordinary log."""
        if self.flush_corners:
            return None  # dovetailed corners: see compute_layout's warning
        f = DEFAULT_TRAPEZOID_SILL_FACTOR if self.sill_kind == SILL_TRAPEZOID else \
            DEFAULT_SILL_FACTOR
        d = self.sill_diameter or f * self.diameter
        return sill_section(self.sill_kind, d, self.sill_height, self.sill_bottom_width,
                            self.sill_top_width)

    @property
    def sill_rise(self) -> float:
        """How much higher every course above the sill sits than it would on
        an ordinary log: the sill's height minus the profile height."""
        s = self.sill
        if s is None:
            return 0.0
        return s.height - self.profile.section(self.course_height).height

    @property
    def resolved_projection_mode(self) -> str:
        if self.projection is not None:
            return PROJECTION_FIXED
        if self.projection_mode not in PROJECTION_MODES:
            raise LayoutError(f"unknown projection mode {self.projection_mode!r}")
        if self.projection_mode == PROJECTION_FIXED:
            raise LayoutError("projection mode 'fixed' needs a projection value")
        return self.projection_mode

    def projection_at(self, angle_deg: float = 90.0) -> float:
        """Projection past a corner whose walls turn by ``angle_deg``."""
        mode = self.resolved_projection_mode
        if mode == PROJECTION_FIXED:
            return float(self.projection)
        if mode == PROJECTION_FACTOR:
            return self.projection_factor * self.diameter
        w = self.plan_width
        sill = self.sill
        if sill is not None:
            # A wider sill crosses the other wall's sill: its notch reaches further.
            w = max(w, 2.0 * sill.half_width)
        return notch_half_extent(w, w, angle_deg) + ILBA_MIN_EXTENSION

    @property
    def plan_width(self) -> float:
        """Width of a log seen from above (twice its largest half width)."""
        return 2.0 * self.profile.section(self.course_height).half_width

    def flush_projection(self, angle_deg: float = 90.0) -> float:
        """Projection that ends a log flush with the crossing wall's face."""
        a = math.radians(angle_deg)
        s = abs(math.sin(a))
        if s < 1e-6:
            return 0.0
        w = self.plan_width / 2.0
        # The crossing log's outer face meets this log's axis at w / sin a.
        return w / s

    @property
    def effective_projection(self) -> float:
        """Projection at a right-angled corner."""
        return self.projection_at(90.0)


@dataclass
class Corner:
    """Where two walls meet at a plan point."""

    index: int
    point: Point2
    wall_in: int  # wall whose end is at this point
    wall_out: int  # wall whose start is at this point
    angle_deg: float  # turn angle between the wall directions
    #: Notch type, filled in by ``notches.plan_notches``.
    notch: str = "none"
    #: "corner" (two wall ends) or "tee": the end of wall ``wall_in`` (an
    #: interior wall) meets wall ``wall_out`` part way along it.
    kind: str = "corner"


@dataclass
class Log:
    wall: int
    course: int  # index within the wall, 0 at the bottom
    start: Point3  # axis start, including projection
    end: Point3  # axis end, including projection
    z: float  # axis elevation
    diameter: float
    #: Flat cut plane below which the log is removed (the half log), or None.
    bottom_cut_z: Optional[float] = None
    #: Flat cut plane above which the log is removed. Reserved (K3's "top log
    #: halved"); always None in step 1.
    top_cut_z: Optional[float] = None
    start_corner: Optional[int] = None
    end_corner: Optional[int] = None
    #: Cross-section in the log's own frame; None means round of ``diameter``.
    section: Optional[Section] = None
    #: A gable course above the eaves height (cut to the roof planes).
    gable: bool = False
    #: The sill (course 0 with the sill section).
    sill: bool = False

    def __post_init__(self):
        if self.section is None:
            self.section = Section(PROFILE_ROUND, self.diameter / 2.0)

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    @property
    def is_half(self) -> bool:
        return self.bottom_cut_z is not None or self.top_cut_z is not None

    @property
    def bottom(self) -> float:
        b = self.z - self.section.below
        return max(b, self.bottom_cut_z) if self.bottom_cut_z is not None else b

    @property
    def top(self) -> float:
        t = self.z + self.section.above
        return min(t, self.top_cut_z) if self.top_cut_z is not None else t

    @property
    def half_width(self) -> float:
        return self.section.half_width


@dataclass
class Wall:
    index: int
    start: Point2  # axis start (plan point)
    end: Point2  # axis end (plan point)
    half_log_start: bool
    projection_start: float
    projection_end: float
    logs: List[Log] = field(default_factory=list)
    #: Distances along the axis (from ``start``) where interior walls join.
    junctions: List[float] = field(default_factory=list)
    #: True for walls from ``extra_walls`` (interior walls).
    interior: bool = False

    @property
    def axis_length(self) -> float:
        return math.dist(self.start, self.end)

    @property
    def direction(self) -> Point2:
        L = self.axis_length
        return ((self.end[0] - self.start[0]) / L, (self.end[1] - self.start[1]) / L)

    @property
    def top(self) -> float:
        return max(log.top for log in self.logs)

    @property
    def bottom(self) -> float:
        return min(log.bottom for log in self.logs)


@dataclass
class Layout:
    params: LogParams
    closed: bool
    walls: List[Wall]
    corners: List[Corner]
    log_count: int
    warnings: List[str] = field(default_factory=list)
    #: Gable roof (``roof.Roof``) when ``params.gable_walls`` is set.
    roof: Optional[object] = None
    #: Floor joists, ceiling beams, foundation (``members.Member``).
    members: list = field(default_factory=list)

    @property
    def logs(self) -> List[Log]:
        return [log for w in self.walls for log in w.logs]

    @property
    def purlins(self) -> List[Log]:
        return list(self.roof.purlins) if self.roof is not None else []

    @property
    def all_logs(self) -> List[Log]:
        """Wall logs and purlins."""
        return self.logs + self.purlins

    @property
    def top(self) -> float:
        """Top of the walls below any gable (the eaves height)."""
        return max(lg.top for lg in self.logs if not lg.gable)

    @property
    def height(self) -> float:
        """Tallest wall top above the base plane."""
        return self.top - self.params.base


def clean_plan(points: Sequence[Point2], closed: bool, tol: float = 1e-6) -> List[Point2]:
    """Drop repeated points, a closing duplicate, and collinear middle points."""
    pts = [(float(x), float(y)) for x, y in points]
    out: List[Point2] = []
    for p in pts:
        if not out or math.dist(out[-1], p) > tol:
            out.append(p)
    if closed and len(out) > 1 and math.dist(out[0], out[-1]) <= tol:
        out.pop()

    def collinear(a: Point2, b: Point2, c: Point2) -> bool:
        ux, uy = b[0] - a[0], b[1] - a[1]
        vx, vy = c[0] - b[0], c[1] - b[1]
        cross = ux * vy - uy * vx
        dot = ux * vx + uy * vy
        return abs(cross) <= tol * math.hypot(ux, uy) * math.hypot(vx, vy) and dot > 0

    changed = True
    while changed and len(out) >= 3:
        changed = False
        n = len(out)
        rng = range(n) if closed else range(1, n - 1)
        for i in rng:
            a, b, c = out[i - 1], out[i], out[(i + 1) % n]
            if collinear(a, b, c):
                del out[i]
                changed = True
                break
    return out


def log_count_for_height(params: LogParams) -> int:
    """Largest log count whose tallest wall top stays within wall_height.

    The tallest walls are the ones starting with a whole log: their top is
    ``D + (N - 1) * H`` above the base (``D`` the profile height).
    """
    H, Hw = params.course_height, params.wall_height
    D = params.profile.section(H).height
    if Hw is None:
        raise LayoutError("wall_height is not set")
    if Hw < D - EPS:
        raise LayoutError(f"wall height {Hw} is less than one log height {D}")
    D += params.sill_rise
    return int(math.floor((Hw - D) / H + 1e-9)) + 1


def _signed_area(pts: Sequence[Point2]) -> float:
    a = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i - 1]
        x1, y1 = pts[i]
        a += x0 * y1 - x1 * y0
    return a / 2.0


def _turn_angle(u: Point2, v: Point2) -> float:
    cross = u[0] * v[1] - u[1] * v[0]
    dot = u[0] * v[0] + u[1] * v[1]
    return math.degrees(math.atan2(cross, dot))


def compute_layout(points: Sequence[Point2], params: LogParams, closed: bool = True,
                   extra_walls: Sequence[Tuple[Point2, Point2]] = ()) -> Layout:
    """Compute every log of every wall for a plan polyline.

    ``extra_walls`` are interior wall segments ``(start, end)``. An end that
    lies on another wall's axis (within ``TEE_TOL``) makes a T-junction
    there; the interior wall then starts half a course off that wall, so
    their logs cross like at a corner. Other ends are free (no projection).
    Interior walls get indices after the polyline's walls.
    """
    D, H = params.diameter, params.course_height
    if D <= 0:
        raise LayoutError("log diameter must be positive")
    if H <= 0:
        raise LayoutError("course height must be positive")
    warnings: List[str] = []
    profile = params.profile
    warnings += profile.check(H)
    sec0 = profile.section(H)
    if H > sec0.height + EPS:
        what = "log diameter" if sec0.kind == PROFILE_ROUND else "profile height"
        warnings.append(
            f"course height {H:g} exceeds {what} {sec0.height:g}: logs in a wall will not "
            f"touch ({H - sec0.height:g} mm chinking gap)"
        )

    if params.sill_kind != SILL_SAME and params.flush_corners:
        warnings.append("a thicker or hewn sill is not built with dovetailed corners (flush "
                        "log ends); the sill is an ordinary log")
    elif params.sill is not None and params.sill.u_left < sec0.half_width - EPS:
        warnings.append(f"the sill ({2 * params.sill.u_left:.0f} mm wide) is narrower than "
                        f"the wall logs ({2 * sec0.half_width:.0f} mm)")

    pts = clean_plan(points, closed)
    if closed and len(pts) < 3:
        raise LayoutError("a closed plan needs at least 3 distinct corners")
    if not closed and len(pts) < 2:
        raise LayoutError("a plan needs at least 2 distinct points")

    n_walls = len(pts) if closed else len(pts) - 1
    walls_ends = [(pts[i], pts[(i + 1) % len(pts)]) for i in range(n_walls)]

    # Log count
    if params.wall_height is not None:
        n_logs = log_count_for_height(params)
    else:
        if params.log_count is None or params.log_count < 1:
            raise LayoutError("log count must be at least 1")
        n_logs = int(params.log_count)

    # Which walls start with a half log
    if params.half_log_walls is not None:
        half = {int(i) for i in params.half_log_walls}
        bad = [i for i in half if not 0 <= i < n_walls]
        if bad:
            raise LayoutError(f"half_log_walls has out of range wall indices {sorted(bad)}")
        half_flags = [i in half for i in range(n_walls)]
    else:
        half_flags = [((i % 2) == 0) == params.half_log_first for i in range(n_walls)]

    # Corners: corner at plan point i joins wall i-1 (end) and wall i (start)
    corners: List[Corner] = []
    corner_at_start: List[Optional[int]] = [None] * n_walls
    corner_at_end: List[Optional[int]] = [None] * n_walls

    def unit(a: Point2, b: Point2) -> Point2:
        L = math.dist(a, b)
        return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)

    corner_points = range(len(pts)) if closed else range(1, len(pts) - 1)
    for i in corner_points:
        w_in = (i - 1) % n_walls
        w_out = i % n_walls
        u = unit(*walls_ends[w_in])
        v = unit(*walls_ends[w_out])
        c = Corner(len(corners), pts[i], w_in, w_out, _turn_angle(u, v))
        corner_at_end[w_in] = c.index
        corner_at_start[w_out] = c.index
        corners.append(c)
        if half_flags[w_in] == half_flags[w_out]:
            warnings.append(
                f"walls {w_in} and {w_out} meet at corner {c.index} with the same "
                "half-log start, so their logs sit at the same elevations "
                "(an odd number of walls in a closed plan always has one such corner)"
            )

    def proj(ci: Optional[int]) -> float:
        if ci is None:
            return 0.0
        if params.flush_corners:
            return params.flush_projection(corners[ci].angle_deg)
        return params.projection_at(corners[ci].angle_deg)

    # Inside side of each wall (the D-log's flat face).
    if params.inside_left is not None:
        inside_left = bool(params.inside_left)
    elif closed:
        inside_left = _signed_area(pts) >= 0.0  # counter-clockwise: inside on the left
    else:
        inside_left = True
    section = profile.section(H, inside_left)

    walls: List[Wall] = []
    for i, (a, b) in enumerate(walls_ends):
        s = 1 if half_flags[i] else 0
        p0 = proj(corner_at_start[i])
        p1 = proj(corner_at_end[i])
        u = unit(a, b)
        wall = Wall(i, a, b, bool(s), p0, p1)
        sx, sy = a[0] - u[0] * p0, a[1] - u[1] * p0
        ex, ey = b[0] + u[0] * p1, b[1] + u[1] * p1
        wall.logs += course_logs(params, i, s, n_logs, section, (sx, sy), (ex, ey),
                                 corner_at_start[i], corner_at_end[i])
        walls.append(wall)

    if extra_walls:
        _add_interior_walls(walls, corners, warnings, extra_walls, params, n_logs,
                            profile.interior_section(H, inside_left, params.interior_section))

    lay = Layout(params, closed, walls, corners, n_logs, warnings)
    if params.gable_walls:
        from .roof import plan_roof

        lay.roof = plan_roof(lay, params, warnings)
    if params.floor_joists or params.ceiling_beams or params.foundation != "none":
        from .members import plan_members

        lay.members = plan_members(lay, warnings)
    return lay


def _point_on_axis(w: Wall, p: Point2) -> Optional[float]:
    """Distance along ``w``'s axis of ``p`` if it lies on the axis, else None."""
    L = w.axis_length
    ux, uy = w.direction
    t = (p[0] - w.start[0]) * ux + (p[1] - w.start[1]) * uy
    d = abs((p[0] - w.start[0]) * uy - (p[1] - w.start[1]) * ux)
    if d <= TEE_TOL and -TEE_TOL <= t <= L + TEE_TOL:
        return t
    return None


def _add_interior_walls(walls, corners, warnings, extra_walls, params, n_logs, section):
    D, H = params.diameter, params.course_height
    for j, (a, b) in enumerate(extra_walls):
        a = (float(a[0]), float(a[1]))
        b = (float(b[0]), float(b[1]))
        idx = len(walls)
        L = math.dist(a, b)
        if L <= EPS:
            warnings.append(f"interior wall {j}: zero length; ignored")
            continue
        u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        hosts = []  # (end flag, host wall, axis distance on host)
        for at_end, p in ((False, a), (True, b)):
            for w in walls:
                t = _point_on_axis(w, p)
                if t is not None:
                    hosts.append((at_end, w, t))
                    break
        if not hosts:
            warnings.append(f"interior wall {j}: neither end lies on a wall axis; it stands free")
        # Parity: half a course off the (first) host.
        half = (not hosts[0][1].half_log_start) if hosts else False
        for _, w, _ in hosts[1:]:
            if w.half_log_start == half:
                warnings.append(
                    f"interior wall {j}: walls {hosts[0][1].index} and {w.index} at its ends "
                    "start on the same course parity, so one junction has logs at equal "
                    "elevations")
        proj = {False: 0.0, True: 0.0}
        corner_ids = {False: None, True: None}
        for at_end, w, t in hosts:
            v = (-u[0], -u[1]) if not at_end else u  # direction of travel into the host
            ang = _turn_angle(v, w.direction)
            c = Corner(len(corners), a if not at_end else b, idx, w.index, ang, kind="tee")
            corners.append(c)
            corner_ids[at_end] = c.index
            w.junctions.append(t)
            # A junction too close to a corner (or another junction) of the
            # host: the two crossing footprints overlap and the notches clash.
            sin_a = max(abs(math.sin(math.radians(ang))), 1e-6)
            need = section.half_width * (1.0 + 1.0 / sin_a) + 2 * section.half_width
            ends = [e for e, cid in ((0.0, w.logs[0].start_corner if w.logs else None),
                                     (w.axis_length, w.logs[0].end_corner if w.logs else None))
                    if cid is not None]
            close = [e for e in ends if abs(t - e) < need - EPS]
            close += [e for e in w.junctions[:-1] if abs(t - e) < need - EPS]
            if close:
                warnings.append(
                    f"interior wall {j}: its junction with wall {w.index} is "
                    f"{min(abs(t - e) for e in close):.0f} mm from a corner or another "
                    f"junction on that wall's axis, less than {need:.0f} mm; their notches "
                    "overlap (move it away, at least about two log widths)")
            if abs(math.sin(math.radians(ang))) < 1e-3:
                warnings.append(f"interior wall {j}: runs along wall {w.index}; no junction")
            if params.tee_joint == TEE_BLIND:
                proj[at_end] = 0.0
            elif params.flush_corners:
                proj[at_end] = params.flush_projection(ang)
            else:
                proj[at_end] = params.projection_at(ang)
        wall = Wall(idx, a, b, half, proj[False], proj[True], interior=True)
        s = 1 if half else 0
        sx, sy = a[0] - u[0] * proj[False], a[1] - u[1] * proj[False]
        ex, ey = b[0] + u[0] * proj[True], b[1] + u[1] * proj[True]
        wall.logs += course_logs(params, idx, s, n_logs, section, (sx, sy), (ex, ey),
                                 corner_ids[False], corner_ids[True])
        walls.append(wall)


def course_z(params: LogParams, section: Section, s: int, k: int) -> float:
    """Axis elevation of course ``k`` of a wall with half-start flag ``s``.

    Without a special sill: ``base + below + (k - s/2) H``. With one, the
    sill (course 0) keeps its bottom where an ordinary log's would be (the
    base plane, or half a course lower for a whole sill under a half-start
    wall) and every course above rises by ``sill_rise``, so crossing walls
    stay half a course apart and course 1 meets the sill's top as it would
    an ordinary log's.
    """
    H = params.course_height
    sill = params.sill
    if sill is not None and k == 0:
        return params.base + sill.below - s / 2.0 * H
    rise = params.sill_rise if sill is not None else 0.0
    return params.base + section.below + (k - s / 2.0) * H + rise


def course_logs(params: LogParams, wall: int, s: int, n_logs: int, section: Section,
                a: Point2, b: Point2, c0: Optional[int], c1: Optional[int]) -> List[Log]:
    """The logs of one wall, from axis start ``a`` to end ``b`` (projections
    included)."""
    sill = params.sill
    out = []
    for k in range(n_logs):
        sec = sill if (sill is not None and k == 0) else section
        z = course_z(params, section, s, k)
        cut = None
        if z - sec.below < params.base - EPS and params.half_sill:
            cut = params.base
        out.append(Log(wall=wall, course=k, start=(a[0], a[1], z), end=(b[0], b[1], z), z=z,
                       diameter=2 * sec.radius if (k == 0 and sill is not None) else
                       params.diameter, bottom_cut_z=cut, start_corner=c0, end_corner=c1,
                       section=sec, sill=sill is not None and k == 0))
    return out


def rectangle(length: float, width: float, origin: Point2 = (0.0, 0.0)) -> List[Point2]:
    """Counter-clockwise rectangle of wall axis points."""
    x, y = origin
    return [(x, y), (x + length, y), (x + length, y + width), (x, y + width)]
