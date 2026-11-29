"""Gable ends and purlins: pure Python, no FreeCAD import.

A gable (sadeltak) roof over a log house: the *gable walls* continue above
the eaves height, course by course, and every gable log is cut along the two
roof planes, so the logs shorten towards the ridge and their ends follow the
slope (K3-Cottage "Wall Trimming by Roof Slope", Swedish *gavelröste*,
Norwegian *laftet gavl*). *Purlins* (Swedish *åsar*, Norwegian *åser*: side
purlins and the ridge purlin, *mönsås* / *mønsås*) run from gable to gable
parallel to the eaves walls, project past the gables by the gable overhang
and carry the roof boards; the top log of each eaves wall is the eaves
purlin (Norwegian *raftestokk*, KNL-002: "Øverste stokk på langveggen").

Conventions:

* Each roof plane rises from the axis of one eaves wall (a neighbour of a
  gable wall), at the top of that wall's top log, with slope
  ``tan(pitch)`` towards the ridge: ``z = z0 + tan(pitch) * d`` where ``d``
  is the horizontal distance inward from the eaves wall axis.
* Gable logs above the eaves height are the gable wall's own courses
  ``k = N, N + 1, ...`` (same parity, same course height). A course is
  built while its residue under the roof peak is at least
  ``MIN_GABLE_RESIDUE`` (K3-Cottage: "a log is not created, if the height of
  its residue in the wall is less than the Minimum residue of sawcut").
* Purlins are round logs whose top touches the roof plane (the ridge purlin
  touches both). Gable logs are notched around them; a purlin is never cut,
  so it stays whole from one overhang to the other.

``notches.plan_notches`` turns this into removals (:class:`RoofCut`) and cuts.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

from .layout import EPS, PROFILE_ROUND, Log, Section

Point2 = Tuple[float, float]

#: Wall index used in the log key ``(wall, course)`` of purlins.
PURLIN_WALL = -1

#: K3-Cottage "Minimum residue of sawcut" (40 mm), also used for openings.
MIN_GABLE_RESIDUE = 40.0

DEFAULT_ROOF_PITCH = 27.0
DEFAULT_GABLE_OVERHANG = 500.0
DEFAULT_EAVES_OVERHANG = 500.0
DEFAULT_PURLIN_DIAMETER = 250.0
DEFAULT_PURLIN_COUNT = 1


@dataclass(frozen=True)
class RoofPlane:
    """``z = z0 + slope * ((p - point) . normal)``; normal points to the ridge."""

    eaves_wall: int
    point: Point2
    normal: Point2
    z0: float
    slope: float

    def z_at(self, x: float, y: float) -> float:
        return self.z0 + self.slope * ((x - self.point[0]) * self.normal[0]
                                       + (y - self.point[1]) * self.normal[1])

    def d_at(self, x: float, y: float) -> float:
        """Horizontal distance inward from the eaves wall axis."""
        return (x - self.point[0]) * self.normal[0] + (y - self.point[1]) * self.normal[1]


@dataclass
class Roof:
    pitch_deg: float
    gable_walls: List[int]
    eaves_walls: List[int]
    planes: List[RoofPlane]
    #: Planes cutting each gable wall, by wall index.
    gable_planes: dict = field(default_factory=dict)
    eaves_top: float = 0.0
    ridge_z: Optional[float] = None
    #: Distance between the eaves wall axes (None if they are not parallel).
    span: Optional[float] = None
    gable_overhang: float = DEFAULT_GABLE_OVERHANG
    eaves_overhang: float = DEFAULT_EAVES_OVERHANG
    purlins: List[Log] = field(default_factory=list)
    purlin_labels: List[str] = field(default_factory=list)
    #: Unit plan vector along the ridge, and the roof's extent along it
    #: (gable outer faces plus the gable overhang), measured from the first
    #: eaves plane's ``point``. Set when the eaves walls are parallel.
    ridge_dir: Optional[Point2] = None
    ridge_range: Optional[Tuple[float, float]] = None


def _unit(a: Point2, b: Point2) -> Point2:
    L = math.dist(a, b)
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


def roof_peak_along(log: Log, planes: Sequence[RoofPlane]) -> float:
    """Highest point of the roof surface (lowest plane) along ``log``'s axis."""
    (x0, y0, _), (x1, y1, _) = log.start, log.end

    def lo(t):
        x, y = x0 + t * (x1 - x0), y0 + t * (y1 - y0)
        return min(p.z_at(x, y) for p in planes)

    ts = [0.0, 1.0]
    for i in range(len(planes)):
        for j in range(i + 1, len(planes)):
            a = planes[i].z_at(x0, y0) - planes[j].z_at(x0, y0)
            b = planes[i].z_at(x1, y1) - planes[j].z_at(x1, y1)
            if abs(a - b) > EPS and a * b < 0:
                ts.append(a / (a - b))
    return max(lo(t) for t in ts)


def roof_low_along(log: Log, plane: RoofPlane) -> float:
    """Lowest point of ``plane`` over the log's plan footprint."""
    (x0, y0, _), (x1, y1, _) = log.start, log.end
    w = log.half_width
    dx, dy = _unit((x0, y0), (x1, y1))
    nx, ny = -dy, dx
    return min(plane.z_at(x + sx * w * nx, y + sx * w * ny)
               for x, y in ((x0, y0), (x1, y1)) for sx in (-1, 1))


def plan_roof(layout, params, warnings: List[str]) -> Optional[Roof]:
    """Gable courses (added to the gable walls) and purlins for ``layout``."""
    gables = sorted({int(i) for i in (params.gable_walls or ())})
    if not gables:
        return None
    n_outer = sum(1 for w in layout.walls if not w.interior)
    bad = [g for g in gables if not 0 <= g < n_outer]
    if bad:
        warnings.append(f"gable walls {bad} are not outer walls of the plan; ignored")
        gables = [g for g in gables if g not in bad]
    if not gables:
        return None
    pitch = float(params.roof_pitch)
    if not 0.0 < pitch < 80.0:
        warnings.append(f"roof pitch {pitch:g} degrees is outside 0 to 80; no gables built")
        return None
    slope = math.tan(math.radians(pitch))
    corners = [c for c in layout.corners if c.kind == "corner"]
    planes = {}
    gable_planes = {}
    for g in gables:
        wall = layout.walls[g]
        mid = ((wall.start[0] + wall.end[0]) / 2.0, (wall.start[1] + wall.end[1]) / 2.0)
        nb = [c.wall_in for c in corners if c.wall_out == g] + \
             [c.wall_out for c in corners if c.wall_in == g]
        if len(nb) != 2:
            warnings.append(f"gable wall {g} needs a corner at both ends; no gable built")
            continue
        if g in nb or any(e in gables for e in nb):
            warnings.append(f"gable wall {g}: a neighbouring wall is also a gable; no gable built")
            continue
        gp = []
        for e in nb:
            if e not in planes:
                ew = layout.walls[e]
                ux, uy = ew.direction
                nx, ny = -uy, ux
                if (mid[0] - ew.start[0]) * nx + (mid[1] - ew.start[1]) * ny < 0:
                    nx, ny = -nx, -ny
                planes[e] = RoofPlane(e, ew.start, (nx, ny), ew.top, slope)
            gp.append(planes[e])
        gable_planes[g] = gp
    if not gable_planes:
        return None
    eaves = sorted(planes)
    roof = Roof(pitch, sorted(gable_planes), eaves, [planes[e] for e in eaves], gable_planes,
                eaves_top=max(p.z0 for p in planes.values()),
                gable_overhang=float(params.gable_overhang),
                eaves_overhang=float(params.eaves_overhang))
    if len(eaves) == 2:
        pa, pb = planes[eaves[0]], planes[eaves[1]]
        par = pa.normal[0] * pb.normal[0] + pa.normal[1] * pb.normal[1]
        if par < -1 + 1e-6:
            roof.span = pb.d_at(*pa.point)
            if abs(pa.z0 - pb.z0) > EPS:
                warnings.append(
                    f"eaves walls {eaves[0]} and {eaves[1]} top out at different heights "
                    f"({pa.z0:.0f} and {pb.z0:.0f}); the ridge is off centre")
            # Ridge: where the planes meet.
            d_r = (pb.z0 - pa.z0 + slope * roof.span) / (2 * slope)
            roof.ridge_z = pa.z0 + slope * d_r
        else:
            warnings.append(
                f"eaves walls {eaves[0]} and {eaves[1]} are not parallel; gable logs are cut "
                "to the roof planes but no purlins are built")
    else:
        warnings.append(
            f"the gables have {len(eaves)} different eaves walls (2 expected for one ridge); "
            "gable logs are cut to the roof planes but no purlins are built")

    # Gable courses above the eaves height.
    H = params.course_height
    for g, gp in gable_planes.items():
        wall = layout.walls[g]
        if not wall.logs:
            continue
        top = wall.logs[-1]
        s = 1 if wall.half_log_start else 0
        k = len(wall.logs)
        while k < 10000:
            z = params.base + top.section.below + (k - s / 2.0) * H
            lg = Log(wall=g, course=k, start=(top.start[0], top.start[1], z),
                     end=(top.end[0], top.end[1], z), z=z, diameter=top.diameter,
                     start_corner=top.start_corner, end_corner=top.end_corner,
                     section=top.section, gable=True)
            if roof_peak_along(lg, gp) - lg.bottom < MIN_GABLE_RESIDUE - EPS:
                break
            wall.logs.append(lg)
            k += 1
        # Normal courses wholly above the roof (a steep roof over a long
        # projection) are dropped too.
        keep = [lg for lg in wall.logs
                if roof_peak_along(lg, gp) - lg.bottom >= MIN_GABLE_RESIDUE - EPS]
        if len(keep) < len(wall.logs):
            wall.logs[:] = keep

    if roof.ridge_z is not None and len(roof.gable_walls) == 2:
        _plan_purlins(layout, params, roof, warnings)
    elif roof.ridge_z is not None and params.purlin_count + (1 if params.ridge_purlin else 0):
        warnings.append("purlins need two gable walls (one at each end of the ridge); "
                        "none built")
    return roof


def _plan_purlins(layout, params, roof: Roof, warnings: List[str]) -> None:
    ga, gb = (layout.walls[g] for g in roof.gable_walls)
    pa, pb = roof.planes
    # Ridge direction: along the eaves walls.
    ex, ey = layout.walls[pa.eaves_wall].direction
    W = roof.span
    slope = pa.slope
    cos_p = math.cos(math.radians(roof.pitch_deg))
    Dp = float(params.purlin_diameter)
    Rp = Dp / 2.0
    n = max(0, int(params.purlin_count))

    def along(p):
        return (p[0] - pa.point[0]) * ex + (p[1] - pa.point[1]) * ey

    def gable_cross(wall, line_pt):
        """Distance along the ridge direction where a line through
        ``line_pt`` (parallel to the eaves) crosses ``wall``'s axis."""
        ux, uy = wall.direction
        den = ex * uy - ey * ux
        if abs(den) < 1e-9:
            return None
        wx, wy = wall.start[0] - line_pt[0], wall.start[1] - line_pt[1]
        t = (wx * uy - wy * ux) / den
        return along((line_pt[0] + t * ex, line_pt[1] + t * ey))

    pm = (pa.point[0] + W / 2 * pa.normal[0], pa.point[1] + W / 2 * pa.normal[1])
    ca, cb = gable_cross(ga, pm), gable_cross(gb, pm)
    if ca is not None and cb is not None:
        r = (ga.logs[0].half_width if ga.logs else 0.0) + roof.gable_overhang
        roof.ridge_dir = (ex, ey)
        roof.ridge_range = (min(ca, cb) - r, max(ca, cb) + r)

    lines = []  # (d from plane a, plane z top at that d, label)
    for i in range(1, n + 1):
        d = i * (W / 2.0) / (n + 1)
        lines.append((d, pa, f"side purlin {i} over wall {pa.eaves_wall}"))
        lines.append((W - d, pb, f"side purlin {i} over wall {pb.eaves_wall}"))
    if params.ridge_purlin:
        lines.append(((pb.z0 - pa.z0 + slope * W) / (2 * slope), None, "ridge purlin"))
    lines.sort(key=lambda t: t[0])
    sec = Section(PROFILE_ROUND, Rp)
    for idx, (d, plane, label) in enumerate(lines):
        px = pa.point[0] + d * pa.normal[0]
        py = pa.point[1] + d * pa.normal[1]
        if plane is None:
            z = roof.ridge_z - Rp / cos_p
        else:
            z = plane.z_at(px, py) - Rp / cos_p
        sa, sb = gable_cross(ga, (px, py)), gable_cross(gb, (px, py))
        if sa is None or sb is None:
            warnings.append(f"{label}: runs parallel to a gable wall; skipped")
            continue
        s0, s1 = sorted((sa, sb))
        reach = ga.logs[0].half_width + roof.gable_overhang if ga.logs else roof.gable_overhang
        s0 -= reach
        s1 += reach
        base = (pa.point[0] + d * pa.normal[0], pa.point[1] + d * pa.normal[1])
        start = (base[0] + s0 * ex - along(base) * ex, base[1] + s0 * ey - along(base) * ey, z)
        end = (base[0] + s1 * ex - along(base) * ex, base[1] + s1 * ey - along(base) * ey, z)
        lg = Log(wall=PURLIN_WALL, course=len(roof.purlins), start=start, end=end, z=z,
                 diameter=Dp, section=sec)
        roof.purlins.append(lg)
        roof.purlin_labels.append(label)
        # Clear of the eaves walls and interior walls? (signed distances of
        # each wall's ends from the purlin line, in plan)
        for w in layout.walls:
            if w.index in roof.gable_walls or not w.logs:
                continue
            wtop = max(q.top for q in w.logs)
            if wtop <= lg.bottom + EPS:
                continue
            dist = [(q[0] - px) * pa.normal[0] + (q[1] - py) * pa.normal[1]
                    for q in (w.start, w.end)]
            reach_w = w.logs[0].half_width + Rp
            if min(dist) < reach_w - EPS and max(dist) > -reach_w + EPS:
                warnings.append(
                    f"{label}: its underside ({lg.bottom:.0f}) is below the top of wall "
                    f"{w.index} ({wtop:.0f}) where it passes; the purlin and that wall overlap")
