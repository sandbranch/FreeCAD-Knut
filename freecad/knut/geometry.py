"""Turn layout records into OCCT solids. Needs FreeCAD (Part)."""

import FreeCAD as App
import Part

from .layout import Log, Wall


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


def log_solid(log: Log):
    """Solid for one round log (step 3 will dispatch on the profile here)."""
    start = App.Vector(*log.start)
    end = App.Vector(*log.end)
    axis = end - start
    length = axis.Length
    solid = Part.makeCylinder(log.diameter / 2.0, length, start, axis.normalize())
    if log.bottom_cut_z is not None:
        solid = _clip(solid, log.bottom_cut_z, keep_above=True)
    if log.top_cut_z is not None:
        solid = _clip(solid, log.top_cut_z, keep_above=False)
    return solid


def wall_shape(wall: Wall):
    """Compound of one solid per log. Logs overlap where they are stacked."""
    return Part.makeCompound([log_solid(log) for log in wall.logs])
