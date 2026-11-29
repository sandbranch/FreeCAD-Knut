"""BTLx export (pure Python, no FreeCAD import).

BTLx is design2machine's XML exchange format for timber CNC machining
(cadwork, Hundegger and others); the schema and the manual are published at
https://www.design2machine.com/btlx/ (this targets BTLx 2.3.1,
``BTLx_2_3_1.xsd``; manual ``btlx_2_3_0.pdf``). Neither file is copied into
this repository: the tests download the schema into ``tests/out/`` to
validate against.

Coordinates (manual p5): a part's own system has X along its length, Y
across its height and Z across its width, origin at a corner of the stock
box; its ``Transformation`` places it in the project. Reference sides RS1
to RS4 run round the part (RS1 the face y = 0, RS2 z = 0, RS3 y = height,
RS4 z = width), RS5 and RS6 are the ends. For a log: X along its axis, Y
up, Z = X x Y (to the right of the log's direction); the stock box is the
section's bounding box over the log's length (a half log from its cut).

The frames, the JackRafterCut and Lap readers and ``fit_lap`` are ported
from the FreeCAD Mortise workbench's ``btlx.py`` (same author, same
LGPL-2.1-or-later licence), which ported them from compas_timber (Gramazio
Kohler Research, MIT licence, github.com/gramaziokohler/compas_timber:
``base.py`` ref_sides, ``fabrication/jack_cut.py`` and ``lap.py``). A
reader rebuilds a processing's geometry from its parameters; every
processing written here is checked against the reader, so it rebuilds the
exact region the model removes.

What maps exactly (the processing removes from the stock box exactly what
the log loses inside its raw section):

* JackRafterCut: a gable log's cut along a roof plane (a half space), and
  the plumb end cuts of rafters and roof boards.
* Lap: box-shaped removals square to the part, open on a face: the corner
  laps of square (hewn) logs cut by shape at right angles, the rectangular
  cut-out a squared purlin neck leaves in a gable log, the purlin's own
  squared neck (four laps), floor joist and ceiling beam housings (square),
  window sill and head laps, the jamb slots of openings.
* Openings that pass through a log's whole section split it into pieces;
  each piece is its own part.

Everything else is listed per part in a ``NotExported`` UserAttribute (and
in the returned parts): the round, D-log, two-sided, waney and hewn sill
sections themselves (the part is the bounding box: BTLx has no processing
for a log's round profile), scribed lateral grooves, saddle cups, Nordic
knut necks and haks, dovetail corners (sloped planes), dovetailed joists,
rafter and board notches in the eaves log (sloped), the round (scribed)
purlin joint, notch gaps. BTLx has log-house processings (LogHouseHalfLap,
LogHouseJoint, LogHouseFront, manual pp. 35 to 45): they are box laps on a
square stock too, with more parameters whose sign conventions no reader
here verifies; the plain Lap covers the same box cases, so those are not
used.
"""

from __future__ import annotations

import math
import uuid
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple
from xml.sax.saxutils import quoteattr

VERSION = "2.3.1"
NS = "https://www.design2machine.com"
TOL = 1e-6


# ------------------------------------------------------------ vectors
class Vec:
    __slots__ = ("x", "y", "z")

    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)

    @staticmethod
    def of(p):
        return p if isinstance(p, Vec) else Vec(p[0], p[1], p[2] if len(p) > 2 else 0.0)

    def __add__(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, k):
        return Vec(self.x * k, self.y * k, self.z * k)

    __rmul__ = __mul__

    def __truediv__(self, k):
        return Vec(self.x / k, self.y / k, self.z / k)

    def __neg__(self):
        return Vec(-self.x, -self.y, -self.z)

    def __getitem__(self, i):
        return (self.x, self.y, self.z)[i]

    def __repr__(self):
        return f"Vec({self.x:g}, {self.y:g}, {self.z:g})"

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return Vec(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z,
                   self.x * o.y - self.y * o.x)

    @property
    def length(self):
        return math.sqrt(self.dot(self))

    def normalized(self):
        L = self.length
        return self / L if L > 0 else Vec(self.x, self.y, self.z)

    def rotated(self, axis, deg):
        """Rodrigues rotation about a unit ``axis`` by ``deg`` degrees."""
        k = axis.normalized()
        a = math.radians(deg)
        c, s = math.cos(a), math.sin(a)
        return self * c + k.cross(self) * s + k * (k.dot(self) * (1 - c))


class Frame3:
    """Point and right-handed orthonormal axes (compas Frame semantics:
    the y axis is made square to x, z = x cross y)."""

    def __init__(self, point, xaxis, yaxis):
        x = Vec.of(xaxis).normalized()
        y = Vec.of(yaxis)
        y = (y - x * y.dot(x)).normalized()
        self.point, self.x, self.y = Vec.of(point), x, y
        self.z = x.cross(y)

    def rotated(self, axis, angle, about):
        """The frame turned by angle (radians) about an axis through a point."""
        deg = math.degrees(angle)
        p = about + (self.point - about).rotated(axis, deg)
        return Frame3(p, self.x.rotated(axis, deg), self.y.rotated(axis, deg))

    def at(self, a, b, c=0.0):
        return self.point + self.x * a + self.y * b + self.z * c


def signed_angle(u, v, n):
    """Angle from u to v in degrees, signed by n (compas angle_vectors_signed)."""
    u, v = u.normalized(), v.normalized()
    a = math.degrees(math.acos(max(-1.0, min(1.0, u.dot(v)))))
    return -a if u.cross(v).dot(n) < 0 else a


# ------------------------------------------------------------ parts
class Part:
    """A BTLx part: the stock box in the world (origin corner and axes)."""

    def __init__(self, name, origin, X, Y, length, height, width):
        self.name = name
        self.X = Vec.of(X).normalized()
        self.Y = Vec.of(Y).normalized()
        self.Z = self.X.cross(self.Y)
        self.origin = Vec.of(origin)
        self.length, self.height, self.width = length, height, width

    def to_part(self, p):
        d = Vec.of(p) - self.origin
        return Vec(d.dot(self.X), d.dot(self.Y), d.dot(self.Z))

    def to_world(self, p):
        return self.origin + self.X * p[0] + self.Y * p[1] + self.Z * p[2]

    def ref_sides(self):
        """RS1..RS6 as Frame3 in part coordinates (manual p5; compas_timber
        Beam.ref_sides)."""
        X, Y, Z = Vec(1, 0, 0), Vec(0, 1, 0), Vec(0, 0, 1)
        L, H, W = self.length, self.height, self.width
        return (Frame3(Vec(0, 0, 0), X, Z),
                Frame3(Vec(0, H, 0), X, -Y),
                Frame3(Vec(0, H, W), X, -Z),
                Frame3(Vec(0, 0, W), X, Y),
                Frame3(Vec(0, 0, 0), Z, Y),
                Frame3(Vec(L, H, 0), Z, -Y))

    def side_size(self, i):
        if i in (0, 2):
            return self.length, self.width
        if i in (1, 3):
            return self.length, self.height
        return self.width, self.height

    @property
    def box(self):
        return ((0.0, self.length), (0.0, self.height), (0.0, self.width))


def _part_from_points(name, pts, X, Y):
    """The part whose stock box (axes X, Y) holds every world point."""
    X = Vec.of(X).normalized()
    Y = Vec.of(Y)
    Y = (Y - X * Y.dot(X)).normalized()
    Z = X.cross(Y)
    ps = [Vec.of(p) for p in pts]
    xs, ys, zs = [p.dot(X) for p in ps], [p.dot(Y) for p in ps], [p.dot(Z) for p in ps]
    o = X * min(xs) + Y * min(ys) + Z * min(zs)
    return Part(name, o, X, Y, max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))


# ------------------------------------------------------------ readers
def _plane3(p1, p2, p3):
    """Point where three planes (point, normal) meet."""
    (a1, n1), (a2, n2), (a3, n3) = p1, p2, p3
    den = n1.dot(n2.cross(n3))
    if abs(den) < 1e-12:
        raise ValueError("planes do not meet in a point")
    return (n2.cross(n3) * n1.dot(a1) + n3.cross(n1) * n2.dot(a2)
            + n1.cross(n2) * n3.dot(a3)) / den


def jack_plane_from_params(part, side, orientation, start_x, angle, inclination):
    """(point, normal) of a JackRafterCut's plane, the normal pointing to
    the material cut off (compas_timber JackRafterCut, ported via Mortise)."""
    rs = part.ref_sides()[side]
    p0 = rs.at(start_x, 0.0)
    f = Frame3(p0, rs.x, rs.y)
    if orientation == "end":
        ha, va = math.radians(90 - angle), math.radians(90 - inclination)
    else:
        ha, va = math.radians(angle - 90), math.radians(inclination - 90)
    z0, y0 = f.z, f.y
    f = f.rotated(y0, va, p0).rotated(z0, ha, p0)
    n = f.x if orientation == "end" else -f.x
    return f.point, n


def jack_params(part, side, point, normal):
    """JackRafterCut parameters for a plane (point, normal pointing to the
    material cut off) on reference side ``side``."""
    rs = part.ref_sides()[side]
    n = Vec.of(normal).normalized()
    orientation = "end" if Vec(1, 0, 0).dot(n) > 0 else "start"
    d = n.dot(rs.x)
    if abs(d) < 1e-12:
        raise ValueError("cut plane parallel to the part axis")
    t = (Vec.of(point) - rs.point).dot(n) / d
    av = rs.z.cross(n)
    angle = 180 - abs(signed_angle(rs.x, av, rs.z))
    incl = 180 - abs(signed_angle(rs.z, n, av))
    return orientation, t, angle, incl


def lap_box_from_params(part, side, orientation, start_x, start_y, angle, inclination,
                        slope, length, width, depth, lead_angle=90.0, limited_front=True):
    """The eight corners of a Lap (FaceLimitedStart/End/Bottom yes, Top no,
    Front and Back ``limited_front``; lead faces parallel). Port of
    compas_timber Lap (via Mortise), the top plane on the side itself."""
    rs = part.ref_sides()[side]
    p0 = rs.at(start_x, start_y)
    f = Frame3(p0, -rs.y, rs.x)
    a = angle if orientation == "end" else 180.0 - angle
    f = f.rotated(f.z, math.radians(a), p0)
    axis = f.y if orientation == "end" else -f.y
    f = f.rotated(axis, math.radians(inclination), p0)
    f = f.rotated(f.z, math.radians(slope), p0)
    start = (f.point, f.z)
    end = (f.point - f.z * length, -f.z)
    top = (rs.point, rs.z)
    bf = Frame3(f.point, f.z, f.y)
    ang = math.radians(signed_angle(rs.x, -f.x, rs.y))
    bottom = (bf.point + bf.z * (depth / math.sin(ang)), bf.z)
    bfr = Frame3(bottom[0], bf.x, bf.y)
    if limited_front:
        ff = bfr.rotated(bfr.x, math.radians(lead_angle), bfr.point)
        front = (ff.point, ff.z)
        back = (ff.point - ff.z * width, -ff.z)
    else:
        sides = part.ref_sides()
        fs, bs = sides[(side + 1) % 4], sides[(side - 1) % 4]
        front, back = (fs.point, fs.z), (bs.point, bs.z)
    out = []
    for sp in (start, end):
        for tb in (bottom, top):
            for fb in (front, back):
                out.append(_plane3(sp, tb, fb))
    return out


def _same_points(a, b, tol=1e-6):
    return len(a) == len(b) and all(min((p - q).length for q in b) < tol for p in a)


def lap_limits(limited_front):
    yn = "yes" if limited_front else "no"
    return ('<MachiningLimits FaceLimitedStart="yes" FaceLimitedEnd="yes" '
            'FaceLimitedFront="%s" FaceLimitedBack="%s" FaceLimitedTop="no" '
            'FaceLimitedBottom="yes"/>' % (yn, yn))


def fit_lap(part, pts, tol=1e-6):
    """Lap parameters whose reader box equals the region given by its eight
    corners ``pts`` (part coordinates) exactly; None when no reference side
    and orientation rebuild it (the region's open face must lie on a
    reference side and its walls be square to it). When the region is open
    on several faces, the side with the shallowest lap is used."""
    fits = [f for f in (_fit_lap_side(part, pts, side, tol) for side in range(4)) if f]
    return min(fits, key=lambda f: f["Depth"]) if fits else None


def _fit_lap_side(part, pts, only, tol):
    if len(pts) != 8:
        return None
    for side, rs in enumerate(part.ref_sides()[:4]):
        if side != only:
            continue
        hs = [(q - rs.point).dot(rs.z) for q in pts]
        top = [q for q, h in zip(pts, hs) if abs(h) < tol]
        if len(top) != 4:
            continue
        depth = -min(hs)
        if depth < tol:
            continue
        uv = [((q - rs.point).dot(rs.x), (q - rs.point).dot(rs.y)) for q in top]
        v0, v1 = min(v for _u, v in uv), max(v for _u, v in uv)
        lo = sorted(uv, key=lambda t: (t[1], t[0]))[:2]
        if abs(lo[0][1] - v0) > tol or abs(lo[1][1] - v0) > tol:
            continue
        hi = [t for t in uv if abs(t[1] - v1) < tol]
        if len(hi) != 2:
            continue
        lo.sort()
        hi.sort()
        dx, dy = hi[0][0] - lo[0][0], hi[0][1] - lo[0][1]
        theta = math.degrees(math.atan2(dy, dx))
        n = (dy, -dx)
        nl = math.hypot(*n)
        if nl < tol:
            continue
        length = abs((lo[1][0] - lo[0][0]) * n[0] / nl)
        full = abs(v0) < tol and abs(v1 - part.side_size(side)[1]) < tol
        for limited in ((False, True) if full else (True,)):
            for orientation, (sx, sy) in (("start", lo[0]), ("end", lo[1])):
                for angle in (theta, 180.0 - theta):
                    if not 0.1 <= angle <= 179.9:
                        continue
                    try:
                        box = lap_box_from_params(part, side, orientation, sx, sy, angle,
                                                  90.0, 0.0, length, v1 - v0, depth,
                                                  limited_front=limited)
                    except ValueError:
                        continue
                    if _same_points(box, pts, 1e-5):
                        return {"side": side, "Orientation": orientation, "StartX": sx,
                                "StartY": sy, "Angle": angle, "Inclination": 90.0,
                                "Slope": 0.0, "Length": length, "Width": v1 - v0,
                                "Depth": depth, "MachiningLimits": lap_limits(limited)}
    return None


# ------------------------------------------------------------ helpers
Range3 = Tuple[Tuple[float, float], Tuple[float, float], Tuple[float, float]]


def box_points(rng: Range3) -> List[Vec]:
    (x0, x1), (y0, y1), (z0, z1) = rng
    return [Vec(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]


def aabb(pts, tol=1e-6) -> Optional[Range3]:
    """The axis-aligned box the points span, if they are exactly its eight
    corners (in part coordinates), else None."""
    if len(pts) != 8:
        return None
    rng = tuple((min(p[k] for p in pts), max(p[k] for p in pts)) for k in range(3))
    for p in pts:
        if any(min(abs(p[k] - rng[k][0]), abs(p[k] - rng[k][1])) > tol for k in range(3)):
            return None
    return rng


def clip(rng: Range3, box: Range3, tol=1e-6) -> Optional[Range3]:
    out = []
    for (a0, a1), (b0, b1) in zip(rng, box):
        lo, hi = max(a0, b0), min(a1, b1)
        if hi - lo <= tol:
            return None
        out.append((lo, hi))
    return tuple(out)


def covers_section(rng: Range3, box: Range3, tol=1e-6) -> bool:
    return all(r[0] <= b[0] + tol and r[1] >= b[1] - tol for r, b in zip(rng[1:], box[1:]))


@dataclass
class PartExport:
    part: Part
    number: int
    kind: str = ""
    group: str = ""
    processings: list = field(default_factory=list)  # (kind, params, label)
    skipped: List[str] = field(default_factory=list)


# ------------------------------------------------------------ logs
def log_frame(log):
    """(axis start, X, Y) of a log's part frame (X along the axis, Y up)."""
    s, e = Vec.of(log.start), Vec.of(log.end)
    d = e - s
    d.z = 0.0
    return s, d.normalized(), Vec(0, 0, 1)


def log_part(log, name: str, x0: float = 0.0, x1: Optional[float] = None) -> Part:
    """The stock box of a log (or of a piece from ``x0`` to ``x1`` along
    its axis): the section's bounding box, from the half log's cut."""
    s, X, Y = log_frame(log)
    L = log.length if x1 is None else x1
    Z = X.cross(Y)
    sec = log.section
    y0 = log.bottom - log.z
    y1 = log.top - log.z
    # lateral u (left, along -Z) runs from -u_right to u_left; Z = -u
    z0, z1 = -sec.u_left, sec.u_right
    origin = s + X * x0 + Y * y0 + Z * z0
    return Part(name, origin, X, Y, L - x0, y1 - y0, z1 - z0)


def _log_box_world(log, s0, s1, u0, u1, v0, v1):
    """Eight world corners of a box in a log's frame (s along the axis, u
    lateral to the left, v up from the axis)."""
    s, X, Y = log_frame(log)
    n = Vec(-X.y, X.x, 0.0)
    o = s  # the axis start (at the log's elevation)
    return [o + X * a + n * b + Y * c for a in (s0, s1) for b in (u0, u1) for c in (v0, v1)]


def piece_ranges(log, plan) -> List[Tuple[float, float]]:
    """Ranges along the axis left after openings that pass through the
    whole section (the pieces the log splits into)."""
    from .notches import BoxCut

    gaps = []
    lo_v, hi_v = log.bottom - log.z, log.top - log.z
    for r in plan.removals_for(log):
        if isinstance(r, BoxCut) and r.what == "opening" and r.v0 <= lo_v + TOL and \
                r.v1 >= hi_v - TOL and r.u0 == -math.inf and r.u1 == math.inf:
            gaps.append((r.s0, r.s1))
    out = [(0.0, log.length)]
    for g0, g1 in sorted(gaps):
        nxt = []
        for a, b in out:
            if g1 <= a or g0 >= b:
                nxt.append((a, b))
                continue
            if g0 > a + TOL:
                nxt.append((a, g0))
            if g1 < b - TOL:
                nxt.append((g1, b))
        out = nxt
    return out


def _box_region(part, world_pts, label, procs, skipped, what):
    """Fit a box-shaped removal (eight world corners) as a Lap, clipped to
    the stock box; a box over the whole section is a piece gap (nothing)."""
    pts = [part.to_part(p) for p in world_pts]
    rng = aabb(pts)
    if rng is None:
        skipped.append(f"{what} (not square to the part)")
        return
    c = clip(rng, part.box)
    if c is None:
        return  # outside this piece
    if covers_section(c, part.box):
        if c[0][0] <= TOL and c[0][1] >= part.length - TOL:
            skipped.append(f"{what} takes the whole piece")
        elif c[0][0] > TOL and c[0][1] < part.length - TOL:
            skipped.append(f"{what} cuts through the whole section mid-piece")
        return  # at a piece end: the stock already stops there
    fit = fit_lap(part, box_points(c))
    if fit:
        procs.append(("Lap", fit, label))
    else:
        skipped.append(f"{what} (not a lap)")


def _neck_laps(part, log, neck, label, procs, skipped):
    """A rectangular neck (B x H2 over its span): four laps round it."""
    hx = neck.hexagon
    if abs(hx.top_w - hx.mid_w) > TOL:
        skipped.append("chamfered purlin neck (hexagonal)" if log.wall < 0 else
                       "Nordic knut neck (hexagonal)")
        return
    B, h = hx.mid_w / 2.0, hx.half_h
    big = 2.0 * log.section.bound + 10.0
    for u0, u1, v0, v1 in ((-big, big, h, big), (-big, big, -big, -h),
                           (B, big, -h, h), (-big, -B, -h, h)):
        _box_region(part, _log_box_world(log, neck.s0, neck.s1, u0, u1, v0, v1), label,
                    procs, skipped, "squared neck")


def _jack(part, point, normal, label, procs, skipped, what):
    """A JackRafterCut for the half space beyond (point, normal), verified
    by the reader; skipped when the plane misses the part or runs along it."""
    p = part.to_part(point)
    n = Vec(normal.dot(part.X), normal.dot(part.Y), normal.dot(part.Z)).normalized()
    hs = [(q - p).dot(n) for q in box_points(part.box)]
    if max(hs) <= TOL:
        return  # removes nothing of this piece
    if min(hs) >= -TOL:
        skipped.append(f"{what} takes the whole piece")
        return
    for side in range(4):
        try:
            o, sx, ang, inc = jack_params(part, side, p, n)
        except ValueError:
            break
        if not (0.1 <= ang <= 179.9 and 0.1 <= inc <= 179.9):
            continue
        q, m = jack_plane_from_params(part, side, o, sx, ang, inc)
        if (m - n).length < 1e-7 and abs((q - p).dot(n)) < 1e-6:
            procs.append(("JackRafterCut", {"side": side, "Orientation": o, "StartX": sx,
                                            "StartY": 0.0, "StartDepth": 0.0, "Angle": ang,
                                            "Inclination": inc}, label))
            return
    skipped.append(f"{what} (plane along the part)")


def log_processings(layout, plan, log, part, by_key):
    """(processings, skipped) for one log (or piece of it)."""
    from .notches import (BoxCut, MemberCut, Neck, PlaneHak, RoofCut, TopHak)

    procs, skipped = [], []
    sec = log.section
    if sec.radius is not None or sec.taper:
        name = {"round": "round", "dlog": "D-log", "two_sided": "round on two sides",
                "square": "square with wane", "sill": "hewn trapezoid sill"}.get(sec.kind,
                                                                                sec.kind)
        skipped.append(f"{name} section (the part is its bounding box)")
    for r in plan.removals_for(log):
        if isinstance(r, RoofCut):
            nx, ny = r.normal
            nrm = Vec(-r.slope * nx, -r.slope * ny, 1.0).normalized()
            _jack(part, Vec(r.point[0], r.point[1], r.z0), nrm, "roof cut", procs, skipped,
                  "roof cut")
        elif isinstance(r, BoxCut):
            what = "jamb slot" if r.what == "slot" else "opening"
            big = 2.0 * sec.bound + 10.0
            _box_region(part, _log_box_world(log, r.s0, r.s1, max(r.u0, -big),
                                             min(r.u1, big), max(r.v0, -big),
                                             min(r.v1, big)),
                        what, procs, skipped, what)
        elif isinstance(r, MemberCut):
            m = r.member
            what = f"{m.kind} housing"
            if len(m.face) != 4:
                skipped.append(f"{m.kind} housing ({m.joint or 'shaped'}, not mapped)")
                continue
            _box_region(part, [Vec.of(p) for p in m.points], what, procs, skipped, what)
        elif isinstance(r, Neck):
            _neck_laps(part, log, r, "squared neck", procs, skipped)
        elif isinstance(r, TopHak):
            skipped.append("corner hak on the top (Nordic knut / notch top depth)")
        elif isinstance(r, PlaneHak):
            skipped.append("dovetail (sloped planes)")
    for c in plan.cuts_for(log):
        lo = by_key[c.lower]
        trs = plan.tool_removals(c)
        if c.kind == "groove":
            skipped.append("lateral groove (scribed)")
            continue
        if c.kind == "purlin":
            necks = [r for r in trs if isinstance(r, Neck)]
            if len(necks) != 1 or len(trs) != 1:
                skipped.append("purlin scribed round (not mapped)")
                continue
            if abs(necks[0].hexagon.top_w - necks[0].hexagon.mid_w) > TOL:
                skipped.append("notch for a chamfered purlin neck (not mapped)")
                continue
            nk = necks[0]
            B, h = nk.hexagon.mid_w / 2.0, nk.hexagon.half_h
            # Beyond the neck the round purlin must stay clear of this piece.
            R = lo.section.bound
            clear = True
            for a, b in ((c.s0, nk.s0), (nk.s1, c.s1)):
                if b - a > TOL:
                    pts = [part.to_part(p) for p in _log_box_world(lo, a, b, -R, R, -R, R)]
                    rng = tuple((min(p[k] for p in pts), max(p[k] for p in pts))
                                for k in range(3))
                    if clip(rng, part.box, 1e-3) is not None:
                        clear = False
            if not clear:
                skipped.append("purlin neck cut-out (skewed, not mapped)")
                continue
            _box_region(part, _log_box_world(lo, nk.s0, nk.s1, -B, B, -h, h),
                        "purlin cut-out", procs, skipped, "purlin cut-out")
            continue
        lsec = lo.section
        if lsec.radius is None and not lsec.taper and not trs and c.gap == 0:
            _box_region(part, _log_box_world(lo, c.s0, c.s1, -lsec.u_right, lsec.u_left,
                                             -lsec.below, lsec.above),
                        f"corner lap ({c.kind})", procs, skipped, f"corner lap ({c.kind})")
        else:
            names = {"saddle": "saddle notch", "nordic": "Nordic knut",
                     "enkelhak": "enkelhaksknut", "dovetail": "dovetail",
                     "half_dovetail": "half dovetail"}
            skipped.append(f"{names.get(c.kind, c.kind)} (not mapped)")
    return procs, _counted(skipped)


def _counted(notes):
    out, seen = [], {}
    for n in notes:
        seen[n] = seen.get(n, 0) + 1
    for n in notes:
        if n in seen:
            k = seen.pop(n)
            out.append(n if k == 1 else f"{n} x{k}")
    return out


# ------------------------------------------------------------ members
def member_part(m, name: str) -> Tuple[Part, list, List[str]]:
    """(part, processings, skipped) of a sawn member."""
    pts = [Vec.of(p) for p in m.points]
    procs, skipped = [], []
    if m.kind == "board" and m.dims and abs(m.dims[0] - m.length) < 1e-6:
        # boards on the rafters: along the ridge, square sawn, square ends
        f = [Vec.of(p) for p in m.face]
        return _part_from_points(name, pts, Vec.of(m.extrude), f[3] - f[0]), procs, skipped
    if m.kind == "ridge board":
        # along the ridge, Y across the board's thickness, cut plumb at the ridge
        f = [Vec.of(p) for p in m.face]
        part = _part_from_points(name, pts, Vec.of(m.extrude), f[3] - f[0])
        h = Vec(f[1].x - f[0].x, f[1].y - f[0].y, 0.0).normalized()
        _jack(part, max(pts, key=lambda p: p.dot(h)), h, "plumb cut at the ridge", procs,
              skipped, "ridge mitre")
        return part, procs, skipped
    if m.kind in ("rafter", "board"):
        f = [Vec.of(p) for p in m.face]
        X = (f[1] - f[0]).normalized()  # up the slope
        Y = Vec(0, 0, 1) - X * X.z
        part = _part_from_points(name, pts, X, Y)
        h = Vec(X.x, X.y, 0.0).normalized()
        lo = min(pts, key=lambda p: p.dot(h))
        hi = max(pts, key=lambda p: p.dot(h))
        _jack(part, lo, -h, "plumb cut at the eaves", procs, skipped, "eaves cut")
        _jack(part, hi, h, "plumb cut at the ridge", procs, skipped, "ridge cut")
        return part, procs, skipped
    if len(m.face) == 4 and abs(m.extrude[2]) < TOL:
        X = Vec.of(m.extrude)
        return _part_from_points(name, pts, X, Vec(0, 0, 1)), procs, skipped
    # vertical prism of a plan outline (dovetailed joist)
    f = [Vec.of(p) for p in m.face]
    X = (f[5] - f[0]) if len(f) == 12 else (f[1] - f[0])
    X.z = 0.0
    skipped.append("dovetail ends (laxstjärt, not mapped)")
    return _part_from_points(name, pts, X, Vec(0, 0, 1)), procs, skipped


def buck_part(poly, z0, z1, direction, name: str, slotted: bool):
    """(part, processings, skipped) of a buck (vertical, along Z)."""
    pts = [Vec(x, y, z) for x, y in poly for z in (z0, z1)]
    part = _part_from_points(name, pts, Vec(0, 0, 1), Vec(direction[0], direction[1], 0))
    skipped = ["comb (T-beitski profile, not mapped)"] if slotted else []
    return part, [], skipped


# ------------------------------------------------------------ export
def export_parts(layout, plan, openings=(), pieces: Optional[Dict] = None) -> List[PartExport]:
    """Every log piece, purlin and sawn member of a layout as BTLx parts.

    ``pieces`` maps a log key to its measured ranges along the axis (the
    FreeCAD layer measures the finished solids); without it the ranges come
    from the openings (``piece_ranges``).
    """
    from . import cutlist
    from .notches import key, opening_bucks

    by_key = {key(lg): lg for lg in layout.all_logs}
    out: List[PartExport] = []
    n = 0
    for lg in layout.all_logs:
        k = key(lg)
        rngs = (pieces or {}).get(k) or piece_ranges(lg, plan)
        base = f"P{lg.course + 1}" if lg.wall < 0 else f"W{lg.wall}-{lg.course + 1:02d}"
        if lg.wall < 0:
            kind = "purlin"
        elif lg.sill:
            kind = "half sill" if lg.is_half else "sill"
        else:
            kind = "gable log" if lg.gable else ("half log" if lg.is_half else "log")
        for i, (a, b) in enumerate(rngs):
            name = base if len(rngs) == 1 else f"{base}{'abcdefghijklmnop'[i % 16]}"
            part = log_part(lg, name, a, b)
            procs, skipped = log_processings(layout, plan, lg, part, by_key)
            n += 1
            out.append(PartExport(part, n, kind,
                                  "purlins" if lg.wall < 0 else f"wall {lg.wall}",
                                  procs, skipped))
    rows = cutlist.member_rows(layout, openings)
    ms = [m for m in list(layout.members) + (list(layout.roof.deck)
                                             if layout.roof is not None else [])
          if m.kind in cutlist.MEMBER_MARKS and m.dims is not None]
    mrows = [r for r in rows if r.kind != "buck"]
    for m, r in zip(ms, mrows):
        part, procs, skipped = member_part(m, r.label)
        n += 1
        out.append(PartExport(part, n, m.kind, m.kind + "s", procs, skipped))
    brows = [r for r in rows if r.kind == "buck"]
    bi = 0
    for op in openings:
        wall = layout.walls[op.wall] if 0 <= op.wall < len(layout.walls) else None
        for poly, z0, z1 in opening_bucks(layout, op):
            part, procs, skipped = buck_part(poly, z0, z1, wall.direction, brows[bi].label,
                                             op.slot_width > 0 and op.slot_depth > 0)
            bi += 1
            n += 1
            out.append(PartExport(part, n, "buck", "bucks", procs, skipped))
    return out


_ORDER = {
    "JackRafterCut": ("Orientation", "StartX", "StartY", "StartDepth", "Angle", "Inclination"),
    "Lap": ("Orientation", "StartX", "StartY", "Angle", "Inclination", "Slope", "Length",
            "Width", "Depth", "LeadAngleParallel", "LeadAngle", "LeadInclinationParallel",
            "LeadInclination", "MachiningLimits"),
}
_FIXED = {"Lap": {"LeadAngleParallel": "yes", "LeadAngle": 90.0,
                  "LeadInclinationParallel": "yes", "LeadInclination": 90.0}}


def _num(v):
    if isinstance(v, str):
        return v
    v = 0.0 if abs(v) < 5e-7 else v
    return ("%.6f" % v).rstrip("0").rstrip(".")


def _guid():
    return "{%s}" % str(uuid.uuid4())


def to_xml(project_name: str, parts: Sequence[PartExport],
           program: str = "FreeCAD Knut workbench") -> str:
    """BTLx document text for a list of PartExport."""
    out = ['<?xml version="1.0" encoding="utf-8"?>',
           '<BTLx xmlns="%s" Version="%s" Language="en">' % (NS, VERSION),
           '  <FileHistory><InitialExportProgram ProgramName=%s/></FileHistory>'
           % quoteattr(program),
           '  <Project Name=%s>' % quoteattr(project_name), '    <Parts>']
    for pe in parts:
        p = pe.part
        out.append('      <Part SingleMemberNumber="%d" Designation=%s Annotation=%s '
                   'Group=%s Length="%s" Height="%s" Width="%s">'
                   % (pe.number, quoteattr(p.name), quoteattr(pe.kind), quoteattr(pe.group),
                      _num(p.length), _num(p.height), _num(p.width)))
        o, X, Y = p.origin, p.X, p.Y
        out.append('        <Transformations><Transformation GUID="%s"><Position>'
                   '<ReferencePoint X="%s" Y="%s" Z="%s"/><XVector X="%s" Y="%s" Z="%s"/>'
                   '<YVector X="%s" Y="%s" Z="%s"/></Position></Transformation>'
                   '</Transformations>'
                   % ((_guid(),) + tuple(_num(c) for c in (o.x, o.y, o.z, X.x, X.y, X.z,
                                                           Y.x, Y.y, Y.z))))
        if pe.skipped:
            out.append('        <UserAttributes><UserAttribute Name="NotExported" '
                       'Value=%s/></UserAttributes>' % quoteattr("; ".join(pe.skipped)))
        if pe.processings:
            out.append('        <Processings>')
            for pid, (kind, prm, label) in enumerate(pe.processings, start=1):
                vals = dict(_FIXED.get(kind, {}))
                vals.update(prm)
                inner = "".join(vals[k] if k == "MachiningLimits"
                                else "<%s>%s</%s>" % (k, _num(vals[k]), k)
                                for k in _ORDER[kind] if k in vals)
                out.append('          <%s Name=%s ProcessID="%d" ReferencePlaneID="%d">'
                           '%s</%s>' % (kind, quoteattr(label), pid, prm["side"] + 1,
                                        inner, kind))
            out.append('        </Processings>')
        out.append('      </Part>')
    out += ['    </Parts>', '  </Project>', '</BTLx>', '']
    return "\n".join(out)


def summary(parts: Sequence[PartExport]) -> Dict[str, int]:
    """Processing counts by kind, plus parts with something not exported."""
    out: Dict[str, int] = {"parts": len(parts)}
    for pe in parts:
        for kind, _p, _l in pe.processings:
            out[kind] = out.get(kind, 0) + 1
        if pe.skipped:
            out["parts with NotExported"] = out.get("parts with NotExported", 0) + 1
    return out
