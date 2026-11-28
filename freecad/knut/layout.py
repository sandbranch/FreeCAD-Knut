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
records (``Corner.notch`` holds the chosen type); profiles other than round
(``LogParams.profile``) are reserved for step 3.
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


@dataclass(frozen=True)
class RoundProfile:
    """A round log cross section. Placeholder for the step 3 profile system."""

    diameter: float
    kind: str = "round"

    @property
    def height(self) -> float:
        """Full height of the uncut profile."""
        return self.diameter

    @property
    def width(self) -> float:
        return self.diameter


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
    #: Reserved for step 3. Only "round" exists today.
    profile_kind: str = "round"

    @property
    def profile(self) -> RoundProfile:
        if self.profile_kind != "round":
            raise LayoutError(f"unknown profile kind {self.profile_kind!r}")
        return RoundProfile(self.diameter)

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
        return notch_half_extent(self.diameter, self.diameter, angle_deg) + ILBA_MIN_EXTENSION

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

    @property
    def length(self) -> float:
        return math.dist(self.start, self.end)

    @property
    def is_half(self) -> bool:
        return self.bottom_cut_z is not None or self.top_cut_z is not None

    @property
    def bottom(self) -> float:
        b = self.z - self.diameter / 2.0
        return max(b, self.bottom_cut_z) if self.bottom_cut_z is not None else b

    @property
    def top(self) -> float:
        t = self.z + self.diameter / 2.0
        return min(t, self.top_cut_z) if self.top_cut_z is not None else t


@dataclass
class Wall:
    index: int
    start: Point2  # axis start (plan point)
    end: Point2  # axis end (plan point)
    half_log_start: bool
    projection_start: float
    projection_end: float
    logs: List[Log] = field(default_factory=list)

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

    @property
    def logs(self) -> List[Log]:
        return [log for w in self.walls for log in w.logs]

    @property
    def top(self) -> float:
        return max(w.top for w in self.walls)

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
    ``D + (N - 1) * H`` above the base.
    """
    D, H, Hw = params.diameter, params.course_height, params.wall_height
    if Hw is None:
        raise LayoutError("wall_height is not set")
    if Hw < D - EPS:
        raise LayoutError(f"wall height {Hw} is less than one log diameter {D}")
    return int(math.floor((Hw - D) / H + 1e-9)) + 1


def _turn_angle(u: Point2, v: Point2) -> float:
    cross = u[0] * v[1] - u[1] * v[0]
    dot = u[0] * v[0] + u[1] * v[1]
    return math.degrees(math.atan2(cross, dot))


def compute_layout(points: Sequence[Point2], params: LogParams, closed: bool = True) -> Layout:
    """Compute every log of every wall for a plan polyline."""
    D, H = params.diameter, params.course_height
    if D <= 0:
        raise LayoutError("log diameter must be positive")
    if H <= 0:
        raise LayoutError("course height must be positive")
    warnings: List[str] = []
    if H > D + EPS:
        warnings.append(
            f"course height {H} exceeds log diameter {D}: logs in a wall will not touch"
        )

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
        return 0.0 if ci is None else params.projection_at(corners[ci].angle_deg)

    walls: List[Wall] = []
    for i, (a, b) in enumerate(walls_ends):
        s = 1 if half_flags[i] else 0
        p0 = proj(corner_at_start[i])
        p1 = proj(corner_at_end[i])
        u = unit(a, b)
        wall = Wall(i, a, b, bool(s), p0, p1)
        sx, sy = a[0] - u[0] * p0, a[1] - u[1] * p0
        ex, ey = b[0] + u[0] * p1, b[1] + u[1] * p1
        for k in range(n_logs):
            z = params.base + D / 2.0 + (k - s / 2.0) * H
            cut = params.base if z - D / 2.0 < params.base - EPS else None
            wall.logs.append(
                Log(
                    wall=i,
                    course=k,
                    start=(sx, sy, z),
                    end=(ex, ey, z),
                    z=z,
                    diameter=D,
                    bottom_cut_z=cut,
                    start_corner=corner_at_start[i],
                    end_corner=corner_at_end[i],
                )
            )
        walls.append(wall)

    return Layout(params, closed, walls, corners, n_logs, warnings)


def rectangle(length: float, width: float, origin: Point2 = (0.0, 0.0)) -> List[Point2]:
    """Counter-clockwise rectangle of wall axis points."""
    x, y = origin
    return [(x, y), (x + length, y), (x + length, y + width), (x, y + width)]
