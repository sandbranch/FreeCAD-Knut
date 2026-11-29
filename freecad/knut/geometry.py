"""Turn layout records into OCCT solids. Needs FreeCAD (Part)."""

from collections import OrderedDict

import FreeCAD as App
import Part

from .layout import Log, Wall
from .notches import BoxCut, Cut, LogKey, MemberCut, Neck, PlaneHak, RoofCut, TopHak, key


def _clip(solid, z, keep_above):
    """Keep the part of ``solid`` above (or below) the plane Z = z."""
    bb = solid.BoundBox
    pad = 10.0
    if keep_above:
        z0, z1 = bb.ZMin - pad, z
    else:
        z0, z1 = z, bb.ZMax + pad
    if z1 <= z0:
        return solid
    box = Part.makeBox(
        bb.XLength + 2 * pad,
        bb.YLength + 2 * pad,
        z1 - z0,
        App.Vector(bb.XMin - pad, bb.YMin - pad, z0),
    )
    cut = solid.cut(box)
    solids = cut.Solids
    if len(solids) != 1:
        raise RuntimeError(f"clipping a log produced {len(solids)} solids")
    return solids[0]


def _cylinder(radius, length, start, direction):
    """Cylinder along ``direction`` with its seam edge on the underside.

    ``Part.makeCylinder`` puts the seam along the local X axis, which for a
    horizontal log can land on the visible top or side (and, for a tool,
    inside the groove it cuts, where it showed as a line). Built along Z and
    rotated so local X points straight down, the seam of a horizontal log
    or tool lies at its lowest line: on a log that is the underside, and a
    tool's lowest line is never inside the upper log it cuts.
    """
    d = App.Vector(direction)
    d.normalize()
    down = App.Vector(0, 0, -1)
    if abs(d.z) > 1 - 1e-9:
        return Part.makeCylinder(radius, length, start, d)
    x = down - d * down.dot(d)
    x.normalize()
    y = d.cross(x)
    m = App.Matrix(x.x, y.x, d.x, start.x,
                   x.y, y.y, d.y, start.y,
                   x.z, y.z, d.z, start.z,
                   0, 0, 0, 1)
    c = Part.makeCylinder(radius, length)
    c.transformShape(m, False)
    return c


def _frame_matrix(log: Log, s0: float = 0.0, lift: float = 0.0):
    """Local (lateral, vertical, axis) -> world, origin on the axis at ``s0``."""
    start, d, n = _frame(log)
    o = start + d * s0 + App.Vector(0, 0, lift)
    return App.Matrix(n.x, 0, d.x, o.x,
                      n.y, 0, d.y, o.y,
                      n.z, 1, d.z, o.z,
                      0, 0, 0, 1)


def section_face(sec, clip_above=None):
    """The section as a planar face in local XY (x lateral, y vertical).

    The disc is built with its seam at the bottom (local -Y), like the
    cylinders. ``clip_above`` keeps only the part with y >= that value.
    """
    big = 2.0 * sec.bound + 10.0

    def lim(x):
        return min(x, big)

    x0, x1 = -lim(sec.right), lim(sec.left)
    y0, y1 = -lim(sec.bottom), lim(sec.top)
    if clip_above is not None:
        y0 = max(y0, clip_above)
    t = sec.taper
    if t:
        # Trapezoid (hewn sill): sides lean in going up. Stop the box 1 mm
        # above the section top (the circle trims it there) so its corners
        # never meet the circle.
        y1 = min(y1, sec.above + 1.0)
        pts = [(-(sec.right - t * y0), y0), (sec.left - t * y0, y0),
               (sec.left - t * y1, y1), (-(sec.right - t * y1), y1)]
    else:
        pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    vs = [App.Vector(x, y, 0) for x, y in pts]
    box = Part.Face(Part.makePolygon(vs + [vs[0]]))
    if sec.radius is None:
        return box
    disc = Part.Face(Part.Wire(Part.makeCircle(sec.radius, App.Vector(), App.Vector(0, 0, 1),
                                               -90, 270)))
    if sec.is_round and clip_above is None:
        return disc
    faces = disc.common(box).Faces
    if len(faces) != 1:
        raise RuntimeError(f"profile section has {len(faces)} faces")
    return faces[0]


def section_prism(log: Log, s0: float, s1: float, clip_above=None, lift=0.0):
    """The log's section extruded along its axis over ``[s0, s1]``.

    ``clip_above`` is relative to the axis; ``lift`` raises the prism.
    """
    face = section_face(log.section, clip_above)
    face.transformShape(_frame_matrix(log, s0, lift), False)
    start, d, n = _frame(log)
    return face.extrude(d * (s1 - s0))


def log_solid(log: Log):
    """Solid for one log: a cylinder when round, else its section extruded."""
    start = App.Vector(*log.start)
    end = App.Vector(*log.end)
    axis = end - start
    length = axis.Length
    if log.section.is_round:
        solid = _cylinder(log.diameter / 2.0, length, start, axis)
    else:
        solid = section_prism(log, 0.0, length)
    if log.bottom_cut_z is not None:
        solid = _clip(solid, log.bottom_cut_z, keep_above=True)
    if log.top_cut_z is not None:
        solid = _clip(solid, log.top_cut_z, keep_above=False)
    return solid


def baked(shape):
    """Copy with its Placement applied to the geometry.

    A shape assigned to ``obj.Shape`` inside ``execute()`` loses its own
    Placement (the object's wins), see FreeCAD-Mortise's notes.
    """
    s = shape.copy()
    if not s.Placement.isIdentity():
        m = s.Placement.toMatrix()
        s.Placement = App.Placement()
        s.transformShape(m, True)
    return s


def _frame(log: Log):
    """Origin, axis direction and lateral direction of a log's cross-section."""
    start = App.Vector(*log.start)
    d = App.Vector(*log.end) - start
    d.z = 0.0
    d.normalize()
    n = App.Vector(-d.y, d.x, 0.0)
    return start, d, n


def _section_prism(log: Log, loops, s0: float, s1: float):
    """Prism along ``log``'s axis over ``[s0, s1]`` of a planar section.

    ``loops`` are closed polygons of (lateral, vertical) points relative to
    the axis; the first is the outer boundary, any others are holes.
    """
    start, d, n = _frame(log)
    z = App.Vector(0, 0, 1)
    origin = start + d * s0

    def wire(pts):
        vs = [origin + n * a + z * v for a, v in pts]
        return Part.makePolygon(vs + [vs[0]])

    face = Part.Face([wire(lp) for lp in loops])
    if not face.isValid():
        face.fix(1e-7, 1e-7, 1e-7)
    return face.extrude(d * (s1 - s0))


def neck_solid(log: Log, neck: Neck):
    """What a log loses to its hexagonal neck: a box section with a hexagonal
    hole, over the neck span. Built directly, no boolean."""
    R = 2.0 * log.section.bound
    outer = [(R, R), (-R, R), (-R, -R), (R, -R)]
    hole = list(reversed(neck.hexagon.vertices()))
    return _section_prism(log, [outer, hole], neck.s0, neck.s1)


def _round_segment_prism(log: Log, lift: float, zr: float, s0: float, s1: float):
    """Prism along ``log``'s axis of the circular segment of its section
    (centre lifted by ``lift``) above the chord ``zr`` above that centre."""
    R = log.diameter / 2.0
    zr = max(min(zr, R - 1e-6), -R + 1e-6)
    a = (R * R - zr * zr) ** 0.5
    start, d, n = _frame(log)
    zv = App.Vector(0, 0, 1)
    o = App.Vector(*log.start) + d * s0 + zv * lift
    p_r, p_l, p_t = o + n * a + zv * zr, o - n * a + zv * zr, o + zv * R
    arc = Part.Arc(p_r, p_t, p_l).toShape()
    chord = Part.LineSegment(p_l, p_r).toShape()
    face = Part.Face(Part.Wire([arc, chord]))
    return face.extrude(d * (s1 - s0))


def tophak_solid(lower: Log, hak: TopHak, logs_by_key, as_tool=False):
    """The lower log's share of a joint: the crossing upper log's section
    (hexagonal neck or round) above its floor, along the upper log's axis.
    ``as_tool`` uses the (higher) tool floor, which leaves the notch gap."""
    up = logs_by_key[hak.upper]
    floor = hak.tool_floor if as_tool else hak.z_m
    zr = floor - up.z  # floor, relative to the upper axis
    u0, u1 = hak.u_tool if (as_tool and hak.u_tool is not None) else (hak.u0, hak.u1)
    if hak.hexagon is not None:
        pts = hak.hexagon.clipped_above(zr)
        return _section_prism(up, [pts], u0, u1)
    if up.section.is_round:
        return _round_segment_prism(up, 0.0, zr, hak.u0, hak.u1)
    return section_prism(up, hak.u0, hak.u1, clip_above=zr)


def planehak_solid(log: Log, hak: PlaneHak, as_tool=False):
    """Everything above the dovetail plane over the footprint: a polyhedron
    with a sloped bottom and vertical sides, built from faces, no boolean."""
    top = log.z + 2.0 * log.section.bound + 10.0
    pts = hak.corners_plan()
    bot = [App.Vector(x, y, hak.z_at(a, b, as_tool)) for (x, y), a, b in pts]
    upp = [App.Vector(x, y, top) for (x, y), a, b in pts]

    def face(vs):
        return Part.Face(Part.makePolygon(vs + [vs[0]]))

    faces = [face(bot), face(list(reversed(upp)))]
    for i in range(4):
        j = (i + 1) % 4
        faces.append(face([bot[i], upp[i], upp[j], bot[j]]))
    solid = Part.Solid(Part.Shell(faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def roofcut_solid(log: Log, r: RoofCut):
    """Everything above a roof plane over the log's span: a polyhedron with
    a sloped (planar) bottom and vertical sides, built from faces."""
    start, d, n = _frame(log)
    w = 2.0 * log.section.bound + 10.0
    plan = [start + d * r.s0 - n * w, start + d * r.s1 - n * w,
            start + d * r.s1 + n * w, start + d * r.s0 + n * w]
    zb = [r.z_at(p.x, p.y) for p in plan]
    top = max(log.z + w, max(zb) + 10.0)
    bot = [App.Vector(p.x, p.y, z) for p, z in zip(plan, zb)]
    upp = [App.Vector(p.x, p.y, top) for p in plan]

    def face(vs):
        return Part.Face(Part.makePolygon(vs + [vs[0]]))

    faces = [face(bot), face(list(reversed(upp)))]
    for i in range(4):
        j = (i + 1) % 4
        faces.append(face([bot[i], upp[i], upp[j], bot[j]]))
    solid = Part.Solid(Part.Shell(faces))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def boxcut_solid(log: Log, r: BoxCut):
    big = 2.0 * log.section.bound + 10.0
    u0, u1 = max(r.u0, -big), min(r.u1, big)
    v0, v1 = max(r.v0, -big), min(r.v1, big)
    loop = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
    return _section_prism(log, [loop], r.s0, r.s1)


def member_solid(m):
    """A member (``members.Member``): its face swept along its vector."""
    vs = [App.Vector(*p) for p in m.face]
    face = Part.Face(Part.makePolygon(vs + [vs[0]]))
    solid = face.extrude(App.Vector(*m.extrude))
    if solid.Volume < 0:
        solid.reverse()
    return solid


def removal_solid(log: Log, r, logs_by_key, as_tool=False):
    if isinstance(r, MemberCut):
        return member_solid(r.member)
    if isinstance(r, BoxCut):
        return boxcut_solid(log, r)
    if isinstance(r, Neck):
        return neck_solid(log, r)
    if isinstance(r, PlaneHak):
        return planehak_solid(log, r, as_tool)
    if isinstance(r, RoofCut):
        return roofcut_solid(log, r)
    return tophak_solid(log, r, logs_by_key, as_tool)


def cut_tool(lower: Log, cut: Cut, removals=(), logs_by_key=None):
    """The lower log over ``[s0, s1]`` along its axis, as shaped.

    Only the part of the lower log that can touch the upper log matters, and
    there its raw shape is a plain cylinder (a half log's flat bottom is
    far below), so the tool starts as a cylinder segment. The lower log's
    own removals inside the span (Nordic neck, its share of the joint) are
    then taken off, so the upper log is cut only where the lower one keeps
    wood.
    """
    start = App.Vector(*lower.start)
    d = (App.Vector(*lower.end) - start).normalize()
    p0 = start + d * cut.s0
    if lower.section.is_round:
        tool = _cylinder(lower.diameter / 2.0, cut.s1 - cut.s0, p0, d)
    else:
        tool = section_prism(lower, cut.s0, cut.s1)
    if removals:
        tool = tool.cut([removal_solid(lower, r, logs_by_key, as_tool=True)
                         for r in removals])
    if cut.gap > 0:
        if lower.section.is_round:
            # Crown gap: the lower circle lifted by ``gap``, above the lower top.
            R = lower.diameter / 2.0
            cap = _round_segment_prism(lower, cut.gap, R - cut.gap, cut.s0, cut.s1)
        else:
            # The lower section lifted by ``gap``: opens the joint by ``gap``
            # over the top of the lower log.
            cap = section_prism(lower, cut.s0, cut.s1, lift=cut.gap)
        tool = tool.fuse(cap)
    return tool


#: Pieces of a cut log smaller than this (mm^3, 0.05 litre) are dropped.
SLIVER_VOLUME = 5.0e4


def _cut_solid(log: Log, plan, logs_by_key):
    solid = log_solid(log)
    own = plan.removals_for(log)
    cuts = plan.cuts_for(log)
    if not cuts and not own:
        return solid
    tools = [removal_solid(log, r, logs_by_key) for r in own]
    tools += [cut_tool(logs_by_key[c.lower], c, plan.tool_removals(c), logs_by_key)
              for c in cuts]
    result = solid.cut(tools)
    solids = result.Solids
    if len(solids) == 1:
        return solids[0]
    if any(isinstance(r, (BoxCut, RoofCut, MemberCut)) for r in own) or \
            any(c.kind == "purlin" for c in cuts):
        # An opening may split a log into pieces or remove it entirely; a
        # purlin may split a short gable log near the ridge. Pieces below
        # SLIVER_VOLUME (wedges where a purlin meets the roof plane) go.
        keep = [s for s in solids if s.Volume >= SLIVER_VOLUME]
        return Part.makeCompound(keep)
    raise RuntimeError(f"notching log {key(log)} produced {len(solids)} solids")


def _r(x):
    return round(float(x), 6)


def _sec_sig(sec):
    def f(x):
        return None if x is None or x == float("inf") else _r(x)
    return (sec.kind, f(sec.radius), f(sec.left), f(sec.right), f(sec.top), f(sec.bottom),
            _r(sec.taper))


def _hex_sig(h):
    return None if h is None else (_r(h.top_w), _r(h.mid_w), _r(h.half_h))


def _removal_sig(r, z, logs_by_key):
    """A removal relative to elevation ``z`` (the log being built)."""
    if isinstance(r, MemberCut):
        m = r.member
        return ("member", tuple((_r(x), _r(y), _r(zz - z)) for x, y, zz in m.face),
                tuple(_r(c) for c in m.extrude))
    if isinstance(r, Neck):
        return ("neck", _r(r.s0), _r(r.s1), _hex_sig(r.hexagon))
    if isinstance(r, BoxCut):
        return ("box", _r(r.s0), _r(r.s1), _r(r.v0 + 0.0), _r(r.v1),
                _r(max(r.u0, -1e9)), _r(min(r.u1, 1e9)), r.what)
    if isinstance(r, RoofCut):
        return ("roof", _r(r.point[0]), _r(r.point[1]), _r(r.normal[0]), _r(r.normal[1]),
                _r(r.z0 - z), _r(r.slope), _r(r.s0), _r(r.s1))
    if isinstance(r, PlaneHak):
        return ("plane", _r(r.point[0]), _r(r.point[1]), _r(r.e_lo[0]), _r(r.e_lo[1]),
                _r(r.e_up[0]), _r(r.e_up[1]), _r(r.z0 - z), _r(r.ta), _r(r.tb),
                _r(r.a0), _r(r.a1), _r(r.b0), _r(r.b1), _r(r.s0), _r(r.s1), _r(r.lift))
    up = logs_by_key[r.upper]
    return ("tophak", _r(up.start[0]), _r(up.start[1]), _r(up.end[0]), _r(up.end[1]),
            _r(up.z - z), _r(up.diameter), _sec_sig(up.section), _r(r.z_m - z), _r(r.tool_floor - z),
            _r(r.u0), _r(r.u1), _r(r.s0), _r(r.s1), _hex_sig(r.hexagon),
            None if r.u_tool is None else (_r(r.u_tool[0]), _r(r.u_tool[1])))


def signature(log: Log, plan, logs_by_key):
    """Everything that shapes a notched log, with elevations relative to it.

    Two logs with equal signatures are congruent up to a vertical
    translation by the difference of their axis elevations. Most courses of
    a wall share one signature, so a wall needs only a few booleans.
    """
    z = log.z
    own = (
        _r(log.start[0]), _r(log.start[1]), _r(log.end[0]), _r(log.end[1]),
        _r(log.diameter), _sec_sig(log.section),
        None if log.bottom_cut_z is None else _r(log.bottom_cut_z - z),
        None if log.top_cut_z is None else _r(log.top_cut_z - z),
        tuple(sorted((_removal_sig(r, z, logs_by_key) for r in plan.removals_for(log)),
                     key=repr)),
    )
    tools = []
    for c in plan.cuts_for(log):
        lo = logs_by_key[c.lower]
        tools.append((
            c.kind,
            _r(lo.start[0]), _r(lo.start[1]), _r(lo.end[0]), _r(lo.end[1]),
            _r(lo.z - z), _r(lo.diameter), _sec_sig(lo.section), _r(c.s0), _r(c.s1), _r(c.gap),
            tuple(sorted((_removal_sig(r, z, logs_by_key) for r in plan.tool_removals(c)),
                         key=repr)),
        ))
    return own, tuple(sorted(tools, key=repr))


#: Notched solids by signature, shared across walls and recomputes. Values
#: are (solid, axis elevation it was built at). Small and bounded: a house
#: has a handful of distinct signatures per wall.
_CACHE: "OrderedDict[tuple, tuple]" = OrderedDict()
_CACHE_SIZE = 512
cache_stats = {"hits": 0, "misses": 0}


def clear_cache():
    _CACHE.clear()
    cache_stats.update(hits=0, misses=0)


def notched_log_solid(log: Log, plan, logs_by_key, use_cache=True):
    """Raw log minus its own removals and every cut tool (grooves, notches)."""
    if not use_cache:
        return _cut_solid(log, plan, logs_by_key)
    sig = signature(log, plan, logs_by_key)
    hit = _CACHE.get(sig)
    if hit is not None:
        _CACHE.move_to_end(sig)
        cache_stats["hits"] += 1
        solid, z0 = hit
        moved = solid.copy()
        moved.translate(App.Vector(0, 0, log.z - z0))
        return baked(moved)
    cache_stats["misses"] += 1
    solid = baked(_cut_solid(log, plan, logs_by_key))
    _CACHE[sig] = (solid, log.z)
    while len(_CACHE) > _CACHE_SIZE:
        _CACHE.popitem(last=False)
    return solid


def wall_shape(wall: Wall, plan=None, logs_by_key=None, use_cache=True):
    """Compound of one solid per log, notched and grooved when ``plan`` is given."""
    if plan is None:
        return Part.makeCompound([baked(log_solid(log)) for log in wall.logs])
    out = []
    for log in wall.logs:
        out += baked(notched_log_solid(log, plan, logs_by_key, use_cache)).Solids
    return Part.makeCompound(out)


def roof_plane_faces(layout):
    """The roof planes as faces: from the eaves overhang to the ridge, over
    the roof's extent along the ridge (gable faces plus gable overhang)."""
    r = layout.roof
    if r is None or r.ridge_dir is None or r.span is None:
        return []
    ex, ey = r.ridge_dir
    s0, s1 = r.ridge_range
    out = []
    for p in r.planes:
        w = layout.walls[p.eaves_wall]
        reach = (w.logs[0].half_width if w.logs else 0.0) + r.eaves_overhang
        # d from this plane's eaves axis: -reach (eaves edge) to the ridge
        other = [q for q in r.planes if q is not p][0]
        d_r = (other.z0 - p.z0 + p.slope * r.span) / (2 * p.slope)
        # ridge_range is measured from the first plane's point; this plane's
        # point sits base_s along the ridge from it.
        base_s = (p.point[0] - r.planes[0].point[0]) * ex + \
            (p.point[1] - r.planes[0].point[1]) * ey
        pts = []
        for s, d in ((s0, -reach), (s1, -reach), (s1, d_r), (s0, d_r)):
            x = p.point[0] + (s - base_s) * ex + d * p.normal[0]
            y = p.point[1] + (s - base_s) * ey + d * p.normal[1]
            pts.append(App.Vector(x, y, p.z0 + p.slope * d))
        out.append(Part.Face(Part.makePolygon(pts + [pts[0]])))
    return out
