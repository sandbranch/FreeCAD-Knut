"""Members that are not wall logs: floor joists, ceiling beams, rafters,
roof boards and foundation blocks. Pure Python, no FreeCAD import.

Every member is a straight prism: a planar convex polygon (``face``, 3D
points) swept along ``extrude``. Members are never cut. Every wall log a
member passes through loses the member's shape (``notches.MemberCut``, an
own removal of that log), so the member stays whole and, by the same
argument as for the notch rule, cannot intersect the log: the log keeps
only wood outside the member.

Sources for the floor and ceiling (details in the README):

* Andersson (ed.) 2016, *Timmerbyggnader*, Hantverkslaboratoriet, p. 79:
  "Fem golvåsar är intimrade mellan varv 1 och 2 i gavelväggarna" (floor
  joists timbered in between courses 1 and 2), p. 70: simple floors rest
  "mellan två timmervarv och ändarna är synliga utifrån" (ends visible
  outside), or in a rebate or ledge in a course.
* Jonsson 2021 (Göteborgs universitet) pp. 36 to 38, Figs. 30 to 34:
  floor joists bound into the lower sills ("undersyllarna") with dovetails
  ("laxstjärt"), one inch in on each side; ``joist_joint = "dovetail"``.
* Riksantikvaren, *Know your house: Log buildings*: joist centre distance
  "previously bigger (0.8 - 1.0 m) than the current standard".
* Sjömar 1988, *Byggnadsteknik och timmermanskonst*, p. 157: cross beams
  tying the long walls, laid in "under väggbandet" (under the top log).
* Fokus på tre 44: sill at least 0.3 m above ground, its outer face about
  30 mm outside the foundation wall; Sjömar p. 86: houses carried on
  stones under the corners ("grundstenar under knutkedjorna").
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import List, Optional, Sequence, Tuple

from .layout import EPS, Log

Point2 = Tuple[float, float]
Point3 = Tuple[float, float, float]


@dataclass(frozen=True)
class Member:
    """A prism: convex planar ``face`` swept along ``extrude``."""

    kind: str  # "joist", "ceiling beam", "floor board", "ceiling board", "rafter",
    # "board", "ridge board", "foundation"
    face: Tuple[Point3, ...]
    extrude: Point3
    label: str = ""
    #: Timber size for the log list: (length, width, thickness/depth), or
    #: None (foundation blocks).
    dims: Optional[Tuple[float, float, float]] = None
    #: How the ends are joined, for the log list ("housed", "dovetail", ...).
    joint: str = ""

    @property
    def volume(self) -> float:
        """Exact prism volume: the face's (vector) area dotted with the sweep."""
        f = self.face
        ax = ay = az = 0.0
        for i in range(len(f)):
            x0, y0, z0 = f[i]
            x1, y1, z1 = f[(i + 1) % len(f)]
            ax += y0 * z1 - z0 * y1
            ay += z0 * x1 - x0 * z1
            az += x0 * y1 - y0 * x1
        ex, ey, ez = self.extrude
        return abs(ax * ex + ay * ey + az * ez) / 2.0

    @property
    def points(self) -> List[Point3]:
        ex, ey, ez = self.extrude
        return list(self.face) + [(x + ex, y + ey, z + ez) for x, y, z in self.face]

    @property
    def z_range(self) -> Tuple[float, float]:
        zs = [p[2] for p in self.points]
        return min(zs), max(zs)

    @property
    def footprint(self) -> List[Point2]:
        return convex_hull([(p[0], p[1]) for p in self.points])

    @property
    def length(self) -> float:
        return math.sqrt(sum(c * c for c in self.extrude))


def convex_hull(pts: Sequence[Point2]) -> List[Point2]:
    """Counter-clockwise convex hull (Andrew's monotone chain)."""
    p = sorted(set((round(x, 9), round(y, 9)) for x, y in pts))
    if len(p) <= 2:
        return list(p)

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lo, up = [], []
    for q in p:
        while len(lo) >= 2 and cross(lo[-2], lo[-1], q) <= 0:
            lo.pop()
        lo.append(q)
    for q in reversed(p):
        while len(up) >= 2 and cross(up[-2], up[-1], q) <= 0:
            up.pop()
        up.append(q)
    return lo[:-1] + up[:-1]


def polygons_overlap(a: Sequence[Point2], b: Sequence[Point2], tol: float = EPS) -> bool:
    """Convex polygons overlap by more than ``tol`` (separating axes)."""
    for poly in (a, b):
        n = len(poly)
        for i in range(n):
            x0, y0 = poly[i]
            x1, y1 = poly[(i + 1) % n]
            nx, ny = y0 - y1, x1 - x0
            L = math.hypot(nx, ny)
            if L < 1e-12:
                continue
            nx, ny = nx / L, ny / L
            pa = [x * nx + y * ny for x, y in a]
            pb = [x * nx + y * ny for x, y in b]
            if max(pa) <= min(pb) + tol or max(pb) <= min(pa) + tol:
                return False
    return True


def log_footprint(log: Log) -> List[Point2]:
    (x0, y0, _), (x1, y1, _) = log.start, log.end
    L = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / L, (y1 - y0) / L
    nx, ny = -uy, ux
    wl, wr = log.section.u_left, log.section.u_right
    return [(x0 - nx * wr, y0 - ny * wr), (x1 - nx * wr, y1 - ny * wr),
            (x1 + nx * wl, y1 + ny * wl), (x0 + nx * wl, y0 + ny * wl)]


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def convex_overlap(pa, ea, pb, eb, tol: float = EPS) -> bool:
    """Separating axis test for two convex polyhedra given by their
    vertices and edge directions (face normals come from edge crosses)."""
    axes = []
    for e1 in ea + eb:
        for e2 in ea + eb:
            c = _cross(e1, e2)
            if _dot(c, c) > 1e-12:
                axes.append(c)
    for ax in axes:
        L = math.sqrt(_dot(ax, ax))
        ax = (ax[0] / L, ax[1] / L, ax[2] / L)
        a = [_dot(p, ax) for p in pa]
        b = [_dot(p, ax) for p in pb]
        if max(a) <= min(b) + tol or max(b) <= min(a) + tol:
            return False
    return True


def member_edges(m: "Member"):
    f = m.face
    return [_sub(f[(i + 1) % len(f)], f[i]) for i in range(len(f))] + [m.extrude]


def log_box(log: Log):
    """Vertices and edge directions of the log's bounding prism."""
    fp = log_footprint(log)
    pts = [(x, y, z) for z in (log.bottom, log.top) for x, y in fp]
    (x0, y0, _), (x1, y1, _) = log.start, log.end
    return pts, [(x1 - x0, y1 - y0, 0.0), (-(y1 - y0), x1 - x0, 0.0), (0.0, 0.0, 1.0)]


def member_hits_log(m: Member, log: Log) -> bool:
    z0, z1 = m.z_range
    if z1 <= log.bottom + EPS or z0 >= log.top - EPS:
        return False
    if not polygons_overlap(m.footprint, log_footprint(log)):
        return False
    pb, eb = log_box(log)
    return convex_overlap(m.points, member_edges(m), pb, eb)


def box_member(kind: str, start: Point2, direction: Point2, length: float, width: float,
               z0: float, z1: float, label: str = "", joint: str = "") -> Member:
    """A rectangular beam ``width`` wide (plan) from ``z0`` to ``z1``, from
    ``start`` along ``direction`` over ``length``."""
    ux, uy = direction
    nx, ny = -uy, ux
    w = width / 2.0
    sx, sy = start
    face = ((sx - nx * w, sy - ny * w, z0), (sx + nx * w, sy + ny * w, z0),
            (sx + nx * w, sy + ny * w, z1), (sx - nx * w, sy - ny * w, z1))
    return Member(kind, face, (ux * length, uy * length, 0.0), label,
                  (length, width, z1 - z0), joint)


def plan_box(kind: str, poly: Sequence[Point2], z0: float, z1: float, label: str = "") -> Member:
    """A vertical prism of a convex plan polygon from ``z0`` to ``z1``."""
    return Member(kind, tuple((x, y, z0) for x, y in poly), (0.0, 0.0, z1 - z0), label)


def _unit(a: Point2, b: Point2) -> Point2:
    L = math.dist(a, b)
    return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)


#: Jonsson 2021 (Göteborgs universitet, Figs. 30 to 34): floor joists bound
#: into the lower sills with a dovetail (*laxstjärt*), marked "En tum in ...
#: på var sin sida" (one inch in on each side) and drawn "ut till noll" (out
#: to nothing at the end); its length is the width of the measuring stick.
JOIST_TAIL_TAPER = 25.4


def dovetail_joist(kind: str, start: Point2, direction: Point2, length: float, width: float,
                   z0: float, z1: float, tail: float, taper: float,
                   label: str = "") -> Member:
    """A joist whose ends are dovetails in plan (Jonsson's laxstjärt): over
    ``tail`` from each end the joist narrows by ``taper`` per side at the
    neck and widens back to ``width`` at the end, so the end cannot pull
    out of its housing. Let in from above: a vertical prism of the
    (non-convex) outline."""
    ux, uy = direction
    nx, ny = -uy, ux
    w = width / 2.0
    n = w - taper
    L, t = length, tail
    tu = [(0, -w), (t, -n), (t, -w), (L - t, -w), (L - t, -n), (L, -w),
          (L, w), (L - t, n), (L - t, w), (t, w), (t, n), (0, w)]
    sx, sy = start
    face = tuple((sx + ux * a + nx * b, sy + uy * a + ny * b, z0) for a, b in tu)
    return Member(kind, face, (0.0, 0.0, z1 - z0), label, (length, width, z1 - z0),
                  "dovetail")


def _bearing(layout, kind: str, warnings: List[str]):
    """(wall a, wall b, beam direction, gap between the axes) for members
    spanning between the two ``beam_walls``, or None with a warning."""
    p = layout.params
    idx = [int(i) for i in (p.beam_walls or ())]
    if len(idx) != 2 or any(not 0 <= i < len(layout.walls) for i in idx) or idx[0] == idx[1]:
        warnings.append(f"{kind}s need two bearing walls (BeamWalls), got {list(idx)}; "
                        "none built")
        return None
    wa, wb = layout.walls[idx[0]], layout.walls[idx[1]]
    if not wa.logs or not wb.logs:
        return None
    ua, ub = wa.direction, wb.direction
    if abs(ua[0] * ub[1] - ua[1] * ub[0]) > 1e-6:
        warnings.append(f"bearing walls {idx[0]} and {idx[1]} are not parallel; "
                        f"no {kind}s built")
        return None
    # Beam direction: across, from wall a to wall b.
    nx, ny = -ua[1], ua[0]
    gap = (wb.start[0] - wa.start[0]) * nx + (wb.start[1] - wa.start[1]) * ny
    if gap < 0:
        nx, ny, gap = -nx, -ny, -gap
    if gap < EPS:
        warnings.append(f"bearing walls {idx[0]} and {idx[1]} lie on one line; no {kind}s")
        return None
    return wa, wb, (nx, ny), gap


def _bays(layout, wa, beam_dir, split: bool) -> List[Tuple[float, float]]:
    """Clear spans along wall ``wa`` (distances from its start point)
    between the inner faces of the walls crossing it at its ends, split by
    interior walls running parallel to the beams when ``split``."""
    L = wa.axis_length

    def end_face(corner_id, at_end):
        if corner_id is None:
            return 0.0
        c = layout.corners[corner_id]
        other = c.wall_out if at_end else c.wall_in
        if c.kind != "corner" or other >= len(layout.walls) or not layout.walls[other].logs:
            return 0.0
        w = layout.walls[other].logs[0].half_width
        s = abs(math.sin(math.radians(c.angle_deg))) or 1.0
        return w / s

    a0 = end_face(wa.logs[0].start_corner, False)
    a1 = L - end_face(wa.logs[0].end_corner, True)
    if not split:
        return [(a0, a1)]
    ux, uy = wa.direction
    cuts = []
    for c in layout.corners:
        if c.kind != "tee" or c.wall_out != wa.index:
            continue
        iw = layout.walls[c.wall_in]
        if not iw.logs:
            continue
        di = iw.direction
        if abs(di[0] * beam_dir[1] - di[1] * beam_dir[0]) > 1e-6:
            continue  # not parallel to the beams: the beams cross it
        t = (c.point[0] - wa.start[0]) * ux + (c.point[1] - wa.start[1]) * uy
        hw = max(max(lg.section.u_left, lg.section.u_right) for lg in iw.logs)
        cuts.append((t - hw, t + hw))
    out, lo = [], a0
    for c0, c1 in sorted(cuts):
        if c1 <= lo or c0 >= a1:
            continue
        if c0 > lo:
            out.append((lo, c0))
        lo = max(lo, c1)
    if lo < a1:
        out.append((lo, a1))
    return out


def _beam_course(layout, kind: str, course_of, width: float, height: float,
                 spacing: float, ends: str, warnings: List[str],
                 joint: str = "housed", tail: float = 0.0,
                 taper: float = JOIST_TAIL_TAPER) -> List[Member]:
    """Beams across the house between the two ``beam_walls``, centred on a
    course seam of the first bearing wall chosen by ``course_of(wall)``,
    evenly spaced in each bay (``_bays``)."""
    p = layout.params
    got = _bearing(layout, kind, warnings)
    if got is None:
        return []
    wa, wb, (nx, ny), gap = got
    ua = wa.direction
    k = course_of(wa)
    if k is None:
        return []
    z_seam = (wa.logs[k].z + wa.logs[k + 1].z) / 2.0
    z0, z1 = z_seam - height / 2.0, z_seam + height / 2.0
    bays = [(t0, t1) for t0, t1 in _bays(layout, wa, (nx, ny), p.split_at_interior)
            if t1 - t0 > width]
    if not bays:
        warnings.append(f"no room for {kind}s along wall {wa.index}")
        return []
    ha, hb = wa.logs[0].half_width, wb.logs[0].half_width
    if ends == "axis":
        e0, e1 = 0.0, gap
    else:
        e0, e1 = -ha, gap + hb
    dove = joint == "dovetail"
    # Tail length: chosen as the bearing log's half width (Jonsson: the width
    # of his measuring stick, undimensioned).
    t_len = tail if tail > 0 else min(ha, hb)
    if dove and (taper <= 0 or taper >= width / 2.0 or 2 * t_len >= e1 - e0):
        warnings.append(f"{kind} dovetail (tail {t_len:g}, taper {taper:g}) does not fit a "
                        f"{width:g} mm wide, {e1 - e0:.0f} mm long {kind}; housed square")
        dove = False
    out = []
    for a0, a1 in bays:
        clear = a1 - a0
        n = max(1, int(round(clear / spacing)))
        for i in range(n):
            t = a0 + (i + 0.5) * clear / n
            bx, by = wa.start[0] + ua[0] * t, wa.start[1] + ua[1] * t
            start = (bx + nx * e0, by + ny * e0)
            label = f"{kind} {len(out) + 1}"
            if dove:
                out.append(dovetail_joist(kind, start, (nx, ny), e1 - e0, width, z0, z1,
                                          t_len, taper, label))
            else:
                out.append(box_member(kind, start, (nx, ny), e1 - e0, width, z0, z1, label,
                                      "through" if ends == "through" else
                                      "housed to the axis"))
    return out


def _boards_on(layout, beams: List[Member], kind: str, thickness: float, width: float,
               warnings: List[str]) -> List[Member]:
    """Boards on top of ``beams`` (joists or ceiling beams), running across
    them along the first bearing wall, side by side from one bearing wall's
    inner face to the other's, in every bay between the inner faces of the
    crossing (and, when split, interior) walls. The faces are taken at the
    widest log of each wall, so the boards stop short of round logs and
    never touch them (a real floor leaves that gap along the walls too)."""
    if not beams:
        return []
    got = _bearing(layout, kind, warnings)
    if got is None:
        return []
    wa, wb, (nx, ny), gap = got
    ua = wa.direction
    z0 = max(b.z_range[1] for b in beams)
    z1 = z0 + thickness

    def face(w):
        return max(max(lg.section.u_left, lg.section.u_right) for lg in w.logs)

    lo, hi = face(wa), gap - face(wb)
    if hi - lo <= 0 or width <= 0 or thickness <= 0:
        return []
    m = max(1, int(math.ceil((hi - lo) / width - 1e-9)))
    step = (hi - lo) / m
    out = []
    for a0, a1 in _bays(layout, wa, (nx, ny), layout.params.split_at_interior):
        if a1 - a0 <= EPS:
            continue
        for j in range(m):
            e = lo + (j + 0.5) * step
            start = (wa.start[0] + ua[0] * a0 + nx * e, wa.start[1] + ua[1] * a0 + ny * e)
            out.append(box_member(kind, start, ua, a1 - a0, step, z0, z1,
                                  f"{kind} {len(out) + 1}", "on the beams"))
    return out


def plan_members(layout, warnings: List[str]) -> List[Member]:
    """Floor joists (and boards on them), ceiling beams (and boards on
    them) and the foundation for ``layout``.

    Roof deck members (rafters, boards) are planned by ``roof.plan_roof``
    and appended to ``layout.roof.deck``.
    """
    p = layout.params
    out: List[Member] = []
    if p.floor_joists:
        def floor_course(w):
            k = int(p.joist_course)
            if not 0 <= k < len(w.logs) - 1:
                warnings.append(f"JoistCourse {k} has no seam above it in wall {w.index}; "
                                "no floor joists built")
                return None
            return k
        js = _beam_course(layout, "joist", floor_course, p.joist_width, p.joist_height,
                          p.joist_spacing, p.joist_ends, warnings, p.joist_joint,
                          p.joist_tail_length, p.joist_tail_taper)
        out += js
        if p.floor_boards:
            out += _boards_on(layout, js, "floor board", p.floor_board_thickness,
                              p.floor_board_width, warnings)
    if p.ceiling_beams:
        def ceiling_course(w):
            plain = [lg for lg in w.logs if not lg.gable]
            k = len(plain) - 1 - int(p.ceiling_course)
            if not 0 <= k < len(plain) - 1:
                warnings.append(f"CeilingCourse {p.ceiling_course} has no seam in wall "
                                f"{w.index}; no ceiling beams built")
                return None
            return k
        cs = _beam_course(layout, "ceiling beam", ceiling_course, p.ceiling_width,
                          p.ceiling_height, p.ceiling_spacing, "through", warnings)
        out += cs
        if p.ceiling_boards:
            out += _boards_on(layout, cs, "ceiling board", p.floor_board_thickness,
                              p.floor_board_width, warnings)
    if p.foundation in ("stones", "wall"):
        out += _foundation(layout, warnings)
    return out


def _foundation(layout, warnings: List[str]) -> List[Member]:
    """Corner stones or a continuous foundation wall below the base plane.

    The wall runs under every outer and interior wall, its outer face
    ``foundation_setback`` inside the log's outer face (Fokus på tre 44),
    its inner face under the log's inner face (for round logs: under the
    widest point). Corner stones are squares of
    the log width plus the setback each way, under every corner and
    T-junction (Sjömar: stones under the corner chains).
    """
    p = layout.params
    top = p.base
    bot = p.base - p.foundation_height
    out: List[Member] = []
    outer = [w for w in layout.walls if not w.interior and w.logs]
    if p.foundation == "stones":
        for c in layout.corners:
            ws = [layout.walls[c.wall_in], layout.walls[c.wall_out]]
            if not all(w.logs for w in ws):
                continue
            s = max(w.logs[0].half_width for w in ws) + 2 * p.foundation_setback
            x, y = c.point
            t = min(top, min(w.logs[0].bottom for w in ws))
            out.append(plan_box("foundation", [(x - s, y - s), (x + s, y - s), (x + s, y + s),
                                               (x - s, y + s)], bot, t,
                                f"stone under corner {c.index}"))
        return out
    # Continuous wall under the outer walls: the plan polyline offset to the
    # outside (log outer face minus the setback) and to the inside (log inner
    # face), mitred at the corners, cut into one quadrilateral per wall so
    # the pieces meet without overlapping.
    if not outer:
        return out
    closed = layout.closed
    if p.inside_left is not None and not closed:
        inside_left = bool(p.inside_left)
    else:
        inside_left = _ccw(outer) if closed else True
    n = len(outer)

    def offset_line(w, side):  # side +1: inside, -1: outside
        sec = w.logs[0].section
        ux, uy = w.direction
        lx, ly = -uy, ux  # left normal
        if (side > 0) == inside_left:
            d = sec.u_left if side > 0 else sec.u_left - p.foundation_setback
            nx, ny = lx, ly
        else:
            d = sec.u_right if side > 0 else sec.u_right - p.foundation_setback
            nx, ny = -lx, -ly
        return (w.start[0] + nx * d, w.start[1] + ny * d), (ux, uy), (nx * d, ny * d)

    def meet(la, lb):
        (pa, ua, _), (pb, ub, _) = la, lb
        den = ua[0] * ub[1] - ua[1] * ub[0]
        if abs(den) < 1e-9:
            return None
        t = ((pb[0] - pa[0]) * ub[1] - (pb[1] - pa[1]) * ub[0]) / den
        return (pa[0] + ua[0] * t, pa[1] + ua[1] * t)

    def vertex(i, side, at_end):
        w = outer[i]
        li = offset_line(w, side)
        nb = (i + 1) % n if at_end else (i - 1) % n
        has_nb = closed or (0 <= (i + 1 if at_end else i - 1) < n)
        if has_nb:
            q = meet(li, offset_line(outer[nb], side))
            if q is not None:
                return q
        base = w.end if at_end else w.start
        return (base[0] + li[2][0], base[1] + li[2][1])

    for i, w in enumerate(outer):
        poly = [vertex(i, -1, False), vertex(i, -1, True), vertex(i, 1, True), vertex(i, 1, False)]
        # A whole sill under a half-start wall (half_sill False) sits lower.
        t = min(top, w.logs[0].bottom)
        out.append(plan_box("foundation", poly, bot, t, f"foundation under wall {w.index}"))
    # Interior walls: between the hosts' inner faces.
    for w in layout.walls:
        if not w.interior or not w.logs:
            continue
        sec = w.logs[0].section
        ux, uy = w.direction
        nx, ny = -uy, ux

        def trim(cid):
            if cid is None:
                return 0.0
            c = layout.corners[cid]
            host = layout.walls[c.wall_out]
            s = abs(math.sin(math.radians(c.angle_deg))) or 1.0
            return (host.logs[0].half_width if host.logs else 0.0) / s

        t0, t1 = trim(w.logs[0].start_corner), trim(w.logs[0].end_corner)
        a = (w.start[0] + ux * t0, w.start[1] + uy * t0)
        b = (w.end[0] - ux * t1, w.end[1] - uy * t1)
        L, R = sec.u_left, sec.u_right
        poly = [(a[0] - nx * R, a[1] - ny * R), (b[0] - nx * R, b[1] - ny * R),
                (b[0] + nx * L, b[1] + ny * L), (a[0] + nx * L, a[1] + ny * L)]
        out.append(plan_box("foundation", poly, bot, min(top, w.logs[0].bottom),
                            f"foundation under wall {w.index}"))
    return out


def _ccw(walls) -> bool:
    pts = [w.start for w in walls]
    a = 0.0
    for i in range(len(pts)):
        x0, y0 = pts[i]
        x1, y1 = pts[(i + 1) % len(pts)]
        a += x0 * y1 - x1 * y0
    return a >= 0.0
