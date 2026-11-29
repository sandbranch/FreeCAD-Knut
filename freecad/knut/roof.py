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
  touches both; with rafters, the plane one rafter depth above). Side
  purlins sit in the seams between gable courses (Sjömar 1988 Fig. 98 D;
  Andersson 2016 p. 124). Through the gable a purlin is hewn to a squared
  neck (its own removal, Sjömar Fig. 98 C) and the gable logs lose the
  shaped purlin, i.e. a rectangular cut-out spanning the seam; otherwise a
  purlin is never cut.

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

#: Norwegian "fjordungsraust" (gable height a quarter of the house width,
#: atan(1/2) = 26.6 degrees): "omkring 27°", usual for åstak over most of
#: Østlandet and Trøndelag (no.wikipedia Torvtak, Takvinkel). Sjömar 1988
#: p. 67: most surveyed Swedish buildings about 30 degrees.
DEFAULT_ROOF_PITCH = 27.0
#: Not found in a source (Sjömar Fig. 98 C shows the purlin running on past
#: the gable as the "gavelsprång", undimensioned): chosen.
DEFAULT_GABLE_OVERHANG = 500.0
#: Sjömar 1988 p. 163: "När taksprånget är 40-50 cm ...".
DEFAULT_EAVES_OVERHANG = 450.0
#: Sjömar 1988 Fig. 98: round purlins of 22-23 cm top diameter for a 7-8 m
#: span (18-20 cm when continuous over a cross wall).
DEFAULT_PURLIN_DIAMETER = 220.0
DEFAULT_PURLIN_COUNT = 1
#: One side purlin every second gable course (no.wikipedia Åstak, after
#: Karlsen, Lærebok i lafting: "som oftest ... over annenhver stokk").
DEFAULT_PURLIN_COURSES = 2
#: Squared purlin neck in the gable (Sjömar Fig. 98 C, width B, height H2,
#: undimensioned): chosen as fractions of the purlin diameter, read off the
#: drawing by eye.
NECK_WIDTH_FACTOR = 0.5
NECK_HEIGHT_FACTOR = 0.6
#: Chamfered neck in round gable logs (Sjömar Fig. 98 B, "Åsens infästning
#: med dubbla skåror i rundtimmer": the purlin's top and bottom are hewn to
#: sloping flats, *fasning*, so the neck sits in notches in the gable logs
#: above and below it). Undimensioned; chosen like the Nordic knut neck:
#: width at the axis 0.64 Dp (Bjork 2021's 140/220), height 0.8 Dp, the top
#: and bottom flats ending on the purlin's circle (0.6 Dp wide).
CHAMFER_WIDTH_FACTOR = 0.64
CHAMFER_HEIGHT_FACTOR = 0.8
#: Andersson 2016 p. 52: purlins need a support every 5 to 7 m.
MAX_PURLIN_SPAN = 7000.0
#: Board thickness for a reistro deck: no.wikipedia Torvtak: "helst over
#: 1½" (3,5 cm)" for a sod roof. Board width, rafter size and spacing: chosen.
DEFAULT_BOARD_THICKNESS = 35.0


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
    #: Rafters and roof boards (``members.Member``), never cut.
    deck: list = field(default_factory=list)
    #: Purlin necks through the gables: (width at the axis, height) or None.
    neck: Optional[Tuple[float, float]] = None
    #: Chamfered neck (Sjömar Fig. 98 B): width of its top and bottom flats
    #: on the purlin's circle; None for the squared neck.
    neck_top: Optional[float] = None
    #: Interior walls that rise into the roof as gables (cut to the planes).
    interior_gables: List[int] = field(default_factory=list)
    #: Vertical drop of the purlin tops below the roof planes (rafters).
    purlin_drop: float = 0.0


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
    cos_p = math.cos(math.radians(pitch))
    # With rafters (ås-sparrtak) the gable top (röstlivet) is the rafters'
    # top and the rafters rest on the eaves log: the planes rise one rafter
    # depth (vertical) above the eaves log top.
    rise = params.rafter_height / cos_p if params.roof_deck == "rafters" else 0.0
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
                planes[e] = RoofPlane(e, ew.start, (nx, ny), ew.top + rise, slope)
            gp.append(planes[e])
        gable_planes[g] = gp
    if not gable_planes:
        return None
    eaves = sorted(planes)
    roof = Roof(pitch, sorted(gable_planes), eaves, [planes[e] for e in eaves], gable_planes,
                eaves_top=max(p.z0 for p in planes.values()) - rise,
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

    # Interior walls parallel to the gables rise into the roof too (Sjömar
    # p. 152: side purlins carry the roof "över till gavlar och tvärväggar";
    # Fig. 98 caption: a purlin on the gables and a cross wall). Under
    # rafters they stop at the rafters' undersides.
    if getattr(params, "interior_gables", False) and len(roof.planes) == 2:
        gx, gy = layout.walls[roof.gable_walls[0]].direction
        for w in layout.walls:
            if not w.interior or not w.logs:
                continue
            ux, uy = w.direction
            if abs(ux * gy - uy * gx) > 1e-6:
                continue
            gable_planes[w.index] = [RoofPlane(p.eaves_wall, p.point, p.normal, p.z0 - rise,
                                               p.slope) for p in roof.planes]
            roof.interior_gables.append(w.index)
        if not roof.interior_gables:
            warnings.append("InteriorGables: no interior wall runs parallel to the gables")

    # Gable courses above the eaves height.
    H = params.course_height
    for g, gp in gable_planes.items():
        wall = layout.walls[g]
        if not wall.logs:
            continue
        top = wall.logs[-1]
        k = len(wall.logs)
        while k < 10000:
            z = top.z + (k - top.course) * H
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
        if params.roof_deck in ("boards", "rafters"):
            _plan_deck(layout, params, roof, warnings)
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

    drop = params.rafter_height / cos_p if params.roof_deck == "rafters" else 0.0
    roof.purlin_drop = drop
    d_ridge = (pb.z0 - pa.z0 + slope * W) / (2 * slope)
    lines = []  # (d from plane a, plane, label)
    courses = max(0, int(getattr(params, "purlin_courses", 0)))
    if courses > 0:
        # Side purlins in the seams between gable courses (Sjömar Fig. 98 D,
        # Andersson 2016 p. 124: "åsarna timras in mellan gavelstockarna"),
        # one every ``courses`` seams counted down from the ridge.
        logs = ga.logs
        seams = sorted({round((logs[k].z + logs[k + 1].z) / 2.0, 9)
                        for k in range(len(logs) - 1)}, reverse=True)
        w_e = max(layout.walls[pa.eaves_wall].logs[0].half_width,
                  layout.walls[pb.eaves_wall].logs[0].half_width)
        for side, plane in ((0, pa), (1, pb)):
            z0 = plane.z0
            picked = 0
            valid = []
            for zs in seams:
                # axis on the seam, top tangent to the plane (minus the drop)
                d = (zs + Rp / cos_p + drop - z0) / slope
                if d - Rp <= w_e + EPS or zs - Rp <= roof.eaves_top + EPS:
                    continue
                d_other = d_ridge if side == 0 else W - d_ridge
                room = (Rp if params.ridge_purlin else 0.0)
                if d + Rp > d_other - room + EPS:
                    continue
                valid.append((zs, d))
            for j, (zs, d) in enumerate(valid):
                if j % courses:
                    continue
                picked += 1
                dd = d if side == 0 else W - d
                lines.append((dd, plane, f"side purlin {picked} over wall {plane.eaves_wall}"))
        if len(ga.logs) and len(gb.logs) and \
                abs(((ga.logs[0].z - gb.logs[0].z) / params.course_height) % 1.0) > 1e-6:
            warnings.append(f"gable walls {ga.index} and {gb.index} have different course "
                            "levels; the purlins follow the seams of the first")
    else:
        for i in range(1, n + 1):
            d = i * (W / 2.0) / (n + 1)
            lines.append((d, pa, f"side purlin {i} over wall {pa.eaves_wall}"))
            lines.append((W - d, pb, f"side purlin {i} over wall {pb.eaves_wall}"))
    if params.ridge_purlin:
        lines.append((d_ridge, None, "ridge purlin"))
    lines.sort(key=lambda t: t[0])
    sec = Section(PROFILE_ROUND, Rp)
    for idx, (d, plane, label) in enumerate(lines):
        px = pa.point[0] + d * pa.normal[0]
        py = pa.point[1] + d * pa.normal[1]
        if plane is None:
            z = roof.ridge_z - Rp / cos_p - drop
        else:
            z = plane.z_at(px, py) - Rp / cos_p - drop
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
            if w.index in roof.gable_walls or w.index in roof.interior_gables or not w.logs:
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
    if params.purlin_joint == "neck" and roof.purlins:
        B = params.purlin_neck_width or NECK_WIDTH_FACTOR * Dp
        H2 = params.purlin_neck_height or NECK_HEIGHT_FACTOR * Dp
        if (B / 2) ** 2 + (H2 / 2) ** 2 >= Rp * Rp - EPS:
            warnings.append(f"purlin neck {B:g} x {H2:g} does not fit inside the "
                            f"{Dp:g} mm purlin; gable logs scribed around the whole purlin")
        else:
            roof.neck = (B, H2)
    elif params.purlin_joint == "chamfer" and roof.purlins:
        B = params.purlin_neck_width or CHAMFER_WIDTH_FACTOR * Dp
        H2 = params.purlin_neck_height or CHAMFER_HEIGHT_FACTOR * Dp
        top = 2.0 * math.sqrt(max(Rp * Rp - (H2 / 2) ** 2, 0.0))
        if H2 >= Dp - EPS or B > Dp - EPS or top > B + EPS:
            warnings.append(f"chamfered purlin neck {B:g} wide, {H2:g} high does not fit the "
                            f"{Dp:g} mm purlin (its flats, {top:.0f} wide on the circle, must "
                            "be narrower than the neck); gable logs scribed around the whole "
                            "purlin")
        else:
            roof.neck = (B, H2)
            roof.neck_top = top
    if roof.ridge_range is not None and roof.purlins:
        clear = (roof.ridge_range[1] - roof.ridge_range[0]) - 2 * roof.gable_overhang \
            - 2 * (ga.logs[0].half_width if ga.logs else 0.0)
        if clear > MAX_PURLIN_SPAN + EPS:
            warnings.append(f"purlins span {clear:.0f} mm between the gables; Andersson 2016 "
                            f"wants a support every 5 to 7 m (a cross wall under them)")


def _plan_deck(layout, params, roof: Roof, warnings: List[str]) -> None:
    """Roof boards on the purlins (reistro) or rafters on the purlins.

    Reistro (no.wikipedia Åstak/Torvtak: "På åstak ble det lagt reistro fra
    mønet til raften"): boards ``board_thickness`` thick lying on the roof
    plane from the eaves overhang to the ridge, side by side over the whole
    roof length (gable overhang to gable overhang). They rest on the purlins
    and on the gable tops; where the eaves log stands proud of the plane it
    loses that wood to them (Sjömar Fig. 100 B: "Trovirket infällt i
    väggbandet").

    Rafters (ås-sparrtak, Andersson 2016 p. 128: "Sparrarnas överkant är
    placerade jäms med röstlivet ... Åsarna ligger därför sparr-tjockleken
    under röstlivet"; Sjömar p. 154: "Sparrarna är upplagda på väggbanden och
    åsen"): ``rafter_width`` x ``rafter_height`` at ``rafter_spacing`` between
    the gables' inner faces, from the eaves overhang to the ridge, notched
    into the eaves log ("hakade ... i ett urtag i väggbandet").
    """
    from .members import Member

    if roof.ridge_dir is None or roof.ridge_range is None or roof.span is None:
        return
    ex, ey = roof.ridge_dir
    s0, s1 = roof.ridge_range
    pa = roof.planes[0]
    cos_p = math.cos(math.radians(roof.pitch_deg))
    d_ridge_a = (roof.planes[1].z0 - pa.z0 + pa.slope * roof.span) / (2 * pa.slope)

    def xy(plane, s, d):
        base_s = (plane.point[0] - pa.point[0]) * ex + (plane.point[1] - pa.point[1]) * ey
        return (plane.point[0] + (s - base_s) * ex + d * plane.normal[0],
                plane.point[1] + (s - base_s) * ey + d * plane.normal[1])

    if params.roof_deck == "boards":
        t = params.board_thickness / cos_p
        wb = params.board_width
        n = max(1, int(math.ceil((s1 - s0) / wb - 1e-9)))
        step = (s1 - s0) / n
    else:
        t = -params.rafter_height / cos_p
        ga, gb = (layout.walls[g] for g in roof.gable_walls)
        # inner faces of the gables along the ridge, from the purlin span
        hw = max(ga.logs[0].half_width, gb.logs[0].half_width)
        lo, hi = s0 + roof.gable_overhang + 2 * hw, s1 - roof.gable_overhang - 2 * hw
        wr = params.rafter_width
        clear = hi - lo - wr
        if clear <= 0:
            return
        n = max(1, int(math.ceil(clear / params.rafter_spacing - 1e-9))) + 1
        step = clear / (n - 1) if n > 1 else 0.0
    for p in roof.planes:
        w = layout.walls[p.eaves_wall]
        reach = (w.logs[0].half_width if w.logs else 0.0) + roof.eaves_overhang
        d_r = d_ridge_a if p is pa else roof.span - d_ridge_a
        for i in range(n):
            if params.roof_deck == "boards":
                sa, width = s0 + i * step, step
                kind = "board"
            else:
                sa, width = lo + i * step, wr
                kind = "rafter"
            pts = []
            for d, dz in ((-reach, 0.0), (d_r, 0.0), (d_r, t), (-reach, t)):
                x, y = xy(p, sa, d)
                pts.append((x, y, p.z0 + p.slope * d + dz))
            if t < 0:  # keep a consistent winding: bottom edge first
                pts = [pts[3], pts[2], pts[1], pts[0]]
            run = (d_r + reach) / cos_p  # length along the slope
            size = (run, width, params.board_thickness) if kind == "board" else \
                (run, width, params.rafter_height)
            roof.deck.append(Member(kind, tuple(pts), (ex * width, ey * width, 0.0),
                                    f"{kind} {i + 1} over wall {p.eaves_wall}", size,
                                    "on the purlins"))
    if params.roof_deck == "rafters" and getattr(params, "rafter_boards", False):
        _boards_on_rafters(layout, params, roof, d_ridge_a, xy, s0, s1)
    if getattr(params, "ridge_boards", False):
        top = params.board_thickness / cos_p if (
            params.roof_deck == "boards" or getattr(params, "rafter_boards", False)) else 0.0
        _ridge_boards(params, roof, d_ridge_a, xy, s0, s1, top)


def _ridge_boards(params, roof: Roof, d_ridge_a, xy, s0, s1, top: float) -> None:
    """Ridge boards (*nockbrädor*): on each roof face one board
    ``board_thickness`` thick and ``ridge_board_width`` wide (up the slope)
    along the whole roof length, lying on top of the deck (``top`` above
    the roof plane, vertically) and cut plumb at the ridge, so the two meet
    on the vertical plane through the ridge and close the joint between the
    two deck faces. Sizes are chosen: the sources read here only show
    boards or poles hung over the ridge to hold the cover (Andersson 2016
    Figs. 6.8, 6.9: "Stoppbräda ... hängslad över nocken").
    """
    from .members import Member

    ex, ey = roof.ridge_dir
    cos_p = math.cos(math.radians(roof.pitch_deg))
    t = params.board_thickness
    w = params.ridge_board_width
    length = s1 - s0
    for p in roof.planes:
        d_r = d_ridge_a if p is roof.planes[0] else roof.span - d_ridge_a
        k = math.sqrt(1.0 + p.slope * p.slope)
        nv = (-p.slope * p.normal[0] / k, -p.slope * p.normal[1] / k, 1.0 / k)
        d0 = d_r - w * cos_p
        a, b = xy(p, s0, d0), xy(p, s0, d_r)
        A = (a[0], a[1], p.z0 + p.slope * d0 + top)
        P = (b[0], b[1], p.z0 + p.slope * d_r + top)
        Ad = tuple(A[j] + nv[j] * t for j in range(3))
        # top face line meets the plumb plane through the ridge
        Q = (b[0], b[1], Ad[2] + p.slope * (p.d_at(*b) - p.d_at(Ad[0], Ad[1])))
        roof.deck.append(Member("ridge board", (A, P, Q, Ad), (ex * length, ey * length, 0.0),
                                f"ridge board over wall {p.eaves_wall}",
                                (length, w, t), "mitred at the ridge"))


def _boards_on_rafters(layout, params, roof: Roof, d_ridge_a, xy, s0, s1) -> None:
    """Roof boards (tro) on top of the rafters, running along the ridge.

    Sjömar 1988 p. 161: "I ås-sparrtak, där tron ligger i husets
    längdriktning" (on rafters the boards lie along the house). Square
    sawn boards ``board_thickness`` thick, ``board_width`` wide measured up
    the slope, side by side from the eaves overhang to the ridge, over the
    roof's length (gable overhang to gable overhang); the last one up each
    side is trimmed to the ridge.
    """
    from .members import Member

    ex, ey = roof.ridge_dir
    cos_p = math.cos(math.radians(roof.pitch_deg))
    t = params.board_thickness
    step = params.board_width * cos_p  # horizontal run of one board
    length = s1 - s0
    for p in roof.planes:
        w = layout.walls[p.eaves_wall]
        reach = (w.logs[0].half_width if w.logs else 0.0) + roof.eaves_overhang
        d_r = d_ridge_a if p is roof.planes[0] else roof.span - d_ridge_a
        k = math.sqrt(1.0 + p.slope * p.slope)
        nv = (-p.slope * p.normal[0] / k, -p.slope * p.normal[1] / k, 1.0 / k)
        n = max(1, int(math.ceil((d_r + reach) / step - 1e-9)))
        for i in range(n):
            da = -reach + i * step
            db = min(d_r, da + step)
            if db - da < 1e-6:
                continue
            pa, pb = xy(p, s0, da), xy(p, s0, db)
            A = (pa[0], pa[1], p.z0 + p.slope * da)
            Bp = (pb[0], pb[1], p.z0 + p.slope * db)
            C = tuple(Bp[j] + nv[j] * t for j in range(3))
            Dd = tuple(A[j] + nv[j] * t for j in range(3))
            roof.deck.append(Member("board", (A, Bp, C, Dd), (ex * length, ey * length, 0.0),
                                    f"board {i + 1} on the rafters over wall {p.eaves_wall}",
                                    (length, (db - da) / cos_p, t), "on the rafters"))
