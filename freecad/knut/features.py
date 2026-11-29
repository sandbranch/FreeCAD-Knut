"""Parametric FreeCAD objects: a LogWallSet holding the plan and shared log
parameters, and one LogWall per plan segment.

The wall set is the single place where parameters live. Each LogWall links
to its set, so FreeCAD's dependency graph recomputes every wall after the
set changes. A wall recomputes the (cheap, pure Python) layout itself and
builds only its own logs, so no layout state needs to be cached or saved.
"""

import os

import FreeCAD as App
import Part

from . import geometry, notches, roof
from .layout import (
    DEFAULT_COURSE_HEIGHT,
    DEFAULT_DIAMETER,
    DEFAULT_PROFILE_WIDTH,
    DEFAULT_PROJECTION_FACTOR,
    PROFILE_DLOG,
    PROFILE_ROUND,
    PROFILE_SQUARE,
    PROFILE_TWO_SIDED,
    INTERIOR_FLAT_BOTH,
    INTERIOR_SAME,
    TEE_BLIND,
    TEE_THROUGH,
    PROJECTION_FACTOR,
    PROJECTION_FIXED,
    PROJECTION_ILBA,
    LayoutError,
    LogParams,
    compute_layout,
    rectangle,
)

#: Profile labels -> layout.PROFILE_* codes.
PROFILE_LABELS = {
    "Round": PROFILE_ROUND,
    "D-log": PROFILE_DLOG,
    "Round on two sides": PROFILE_TWO_SIDED,
    "Square / hewn": PROFILE_SQUARE,
}
PROFILE_KINDS = list(PROFILE_LABELS)
TEE_LABELS = {"Through": TEE_THROUGH, "Blind": TEE_BLIND}
PURLIN_JOINT_LABELS = {"Squared neck (Sjömar Fig. 98)": "neck",
                       "Chamfered neck, round gable logs (Sjömar Fig. 98 B)": "chamfer",
                       "Whole purlin (scribed)": "whole"}
ROOF_DECK_LABELS = {"None": "none", "Boards on purlins (reistro)": "boards",
                    "Rafters on purlins (ås-sparrtak)": "rafters"}
JOIST_END_LABELS = {"Through (ends visible outside)": "through",
                    "Housed to the wall axis": "axis"}
FOUNDATION_LABELS = {"None": "none", "Corner stones": "stones",
                     "Foundation wall": "wall"}
SILL_LABELS = {"Same as wall logs": "same", "Thicker round log": "round",
               "Hewn trapezoid (Sjömar Fig. 42)": "trapezoid"}
JOIST_JOINT_LABELS = {"Square housing": "housed",
                      "Dovetail (laxstjärt, Jonsson 2021)": "dovetail"}
INTERIOR_LABELS = {"Flat both sides": INTERIOR_FLAT_BOTH,
                   "Same as outer walls": INTERIOR_SAME}
#: Enumeration labels shown in the property editor -> notches.NOTCH_* codes.
NOTCH_LABELS = {
    "Saddle (round notch)": notches.NOTCH_SADDLE,
    "Nordic knut (rundknut)": notches.NOTCH_NORDIC,
    "Enkelhaksknut (tröskel + inhak)": notches.NOTCH_ENKELHAK,
    "Dovetail (full)": notches.NOTCH_DOVETAIL,
    "Half dovetail": notches.NOTCH_HALF_DOVETAIL,
    "None (logs overlap)": notches.NOTCH_NONE,
}
NOTCH_TYPES = list(NOTCH_LABELS)
HEIGHT_MODES = ["LogCount", "WallHeight"]
#: ProjectionMode labels -> layout.PROJECTION_* codes.
PROJECTION_LABELS = {
    "ILBA minimum": PROJECTION_ILBA,
    "Factor of D": PROJECTION_FACTOR,
    "Fixed": PROJECTION_FIXED,
}
PROJECTION_MODES = list(PROJECTION_LABELS)


def _set_enum(obj, name, items, default=None):
    """(Re)set an enumeration's items, keeping the current value if valid."""
    current = getattr(obj, name)
    if list(obj.getEnumerationsOfProperty(name) or []) != list(items):
        setattr(obj, name, list(items))
        if current in items:
            setattr(obj, name, current)
        elif default is not None:
            setattr(obj, name, default)


def _add(obj, kind, name, group, doc, value=None, readonly=False):
    if name not in obj.PropertiesList:
        obj.addProperty(kind, name, group, doc)
        if value is not None:
            setattr(obj, name, value)
    if readonly:
        obj.setEditorMode(name, 1)


# --------------------------------------------------------------------------
# Wall set
# --------------------------------------------------------------------------


class LogWallSet:
    """Plan + shared parameters. Its own Shape is the plan axis wire."""

    TYPE = "Knut::LogWallSet"

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        P = "App::Property"
        _add(obj, P + "VectorList", "Points", "Plan",
             "Wall axis crossings (log centre lines seen from above)")
        _add(obj, P + "Bool", "Closed", "Plan", "Plan is a closed loop", True)
        _add(obj, P + "Link", "Base", "Plan",
             "Optional wire or sketch whose vertices replace Points")
        _add(obj, P + "VectorList", "InteriorWalls", "Plan",
             "Interior walls as pairs of points (start, end, start, end, ...). An end on "
             "another wall's axis makes a T-junction there")
        _add(obj, P + "Enumeration", "TeeJoint", "Plan",
             "How interior walls end at a T-junction. Through: the logs pass the other "
             "wall and project outside like a corner. Blind: they stop at its axis "
             "(blind notch, ILBA 3.C)")
        _set_enum(obj, "TeeJoint", list(TEE_LABELS), "Through")
        _add(obj, P + "Length", "Diameter", "Logs", "Log diameter", DEFAULT_DIAMETER)
        _add(obj, P + "Length", "CourseHeight", "Logs",
             "Vertical distance between log axes in one wall (K3 HRow). ILBA groove "
             "rules for equal round logs need about 0.927 D to 0.968 D",
             DEFAULT_COURSE_HEIGHT)
        _add(obj, P + "Enumeration", "HeightMode", "Logs",
             "Drive the wall by log count or by target height")
        if not obj.HeightMode:
            obj.HeightMode = HEIGHT_MODES
        _add(obj, P + "Integer", "LogCount", "Logs", "Logs per wall (HeightMode LogCount)", 12)
        _add(obj, P + "Length", "WallHeight", "Logs",
             "Maximum wall height (HeightMode WallHeight)", 2700.0)
        _add(obj, P + "Bool", "HalfLogFirst", "Logs",
             "Wall 0 starts with a half log; walls alternate around the plan", False)
        migrate_auto = None
        if ("AutoProjection" in obj.PropertiesList
                and "ProjectionMode" not in obj.PropertiesList):
            # Files from step 1/2: AutoProjection True meant ProjectionFactor x D.
            migrate_auto = bool(obj.AutoProjection)
        _add(obj, P + "Enumeration", "ProjectionMode", "Logs",
             "How far logs run past corners. ILBA minimum: notch footprint + 230 mm "
             "(ILBA 2000, 2.E.2; D/2 + 230 at a right angle). Factor of D: "
             "ProjectionFactor x Diameter (K3-Cottage/GOST). Fixed: Projection")
        _set_enum(obj, "ProjectionMode", PROJECTION_MODES, "ILBA minimum")
        if migrate_auto is not None:
            obj.ProjectionMode = "Factor of D" if migrate_auto else "Fixed"
            obj.removeProperty("AutoProjection")
        _add(obj, P + "Float", "ProjectionFactor", "Logs",
             "Projection as a multiple of the diameter in ProjectionMode 'Factor of D' "
             f"(K3-Cottage/GOST: {DEFAULT_PROJECTION_FACTOR})", DEFAULT_PROJECTION_FACTOR)
        _add(obj, P + "Length", "Projection", "Logs",
             "Projection past corners in ProjectionMode 'Fixed'", 355.0)
        _add(obj, P + "Length", "BaseElevation", "Logs", "Elevation of the sill plane", 0.0)
        _add(obj, P + "Enumeration", "SillType", "Sill",
             "Lowest course (syll). Sjömar 1988 p. 82: the sill is thicker than the other "
             "wall logs and often hewn to a trapezoid (Fig. 42). Thicker round log: "
             "SillDiameter. Hewn trapezoid: flat underside, sides leaning in, round top")
        _set_enum(obj, "SillType", list(SILL_LABELS), "Same as wall logs")
        _add(obj, P + "Length", "SillDiameter", "Sill",
             "Sill log diameter; 0 = 1.2 x Diameter (round) or 1.4 x Diameter (hewn), "
             "chosen (no source gives a number)", 0.0)
        _add(obj, P + "Length", "SillHeight", "Sill",
             "Hewn sill: section height (underside hewn flat); 0 = 0.8 x SillDiameter", 0.0)
        _add(obj, P + "Length", "SillBottomWidth", "Sill",
             "Hewn sill: width of the flat underside; 0 = 0.75 x SillDiameter", 0.0)
        _add(obj, P + "Length", "SillTopWidth", "Sill",
             "Hewn sill: width between the sloped sides at the section top; 0 = 0.5 x "
             "SillDiameter", 0.0)
        _add(obj, P + "Bool", "HalfSill", "Sill",
             "Walls that start half a course up begin with a half sill (halvsyll) on the "
             "level base plane (Sjömar p. 82, Fig. 42 F). Off: whole sills everywhere, the "
             "half-start walls' sills half a course lower, below the base plane (Fig. 42 E: "
             "undersides at different heights)", True)
        _add(obj, P + "Enumeration", "Profile", "Profile",
             "Log cross-section. Round; D-log (round outside, flat inside); round on two "
             "sides (flat inside and outside, round top and bottom, K3 'Swedish Cope'); "
             "square / hewn (flat on all four faces, courses flat on flat)")
        _set_enum(obj, "Profile", PROFILE_KINDS, "Round")
        _add(obj, P + "Length", "ProfileWidth", "Profile",
             "Round on two sides and square: width between the flat faces. D-log: from the "
             "round outside to the flat inside face", DEFAULT_PROFILE_WIDTH)
        _add(obj, P + "Length", "ProfileHeight", "Profile",
             "Square / hewn: profile height; 0 = the course height (flat on flat)", 0.0)
        _add(obj, P + "Bool", "Wane", "Profile",
             "Square / hewn: keep the log's round corners (the hewn faces cut from a log "
             "of Diameter)", False)
        _add(obj, P + "Bool", "InsideLeft", "Profile",
             "Open plans: the inside (D-log flat face) is left of the wall direction. "
             "Closed plans take it from the plan's orientation", True)
        new_interior = "InteriorSection" not in obj.PropertiesList
        _add(obj, P + "Enumeration", "InteriorSection", "Profile",
             "D-log only: interior walls have an inside face on both sides. Flat both "
             "sides: sawn flat on both faces to ProfileWidth, centred (a 'round on two "
             "sides' section of the same wall thickness). Same as outer walls: the D-log "
             "section with its flat face on one side")
        _set_enum(obj, "InteriorSection", list(INTERIOR_LABELS), "Flat both sides")
        if new_interior and getattr(self, "_restoring", False):
            # Files saved before this property: keep their geometry.
            obj.InteriorSection = "Same as outer walls"
        _add(obj, P + "Enumeration", "NotchType", "Corners",
             "Corner notch type. Saddle: cup on the underside of the upper log, "
             "scribed to the crossing log below (NotchTopDepth moves part of it onto "
             "the lower log). Nordic knut: every log shaped to a hexagonal neck at the "
             "corner, with an upper and a lower hak meeting midway between the axes. "
             "Dovetails (flat-sided profiles): log ends flush, tails sloped to shed water "
             "outwards and lock each log against pulling out")
        _set_enum(obj, "NotchType", NOTCH_TYPES)
        _add(obj, P + "Length", "NotchTopDepth", "Corners",
             "Saddle only: part of the notch cut into the top of the lower log "
             "(K3-Cottage hUp; 0 = all of it in the underside of the upper log)", 0.0)
        _add(obj, P + "Float", "NeckWidthFactor", "Corners",
             "Nordic knut: neck width at mid height as a fraction of the diameter "
             "(Bjork 2021: 140 mm for a 220 mm log)", notches.DEFAULT_NECK_WIDTH_FACTOR)
        _add(obj, P + "Length", "InhakDepth", "Corners",
             "Enkelhaksknut: depth of the inhak below the threshold (tröskel); 0 = H/8 "
             "(read off Bjork 2021, drawing KBY612-02-01)", 0.0)
        _add(obj, P + "Angle", "DovetailSlope", "Corners",
             "Dovetails (square, hewn and two-sided logs only): slope of the tail faces. "
             "About 15 degrees (Stonehouse, BC Log School); Gott uses 1:3 (18.4)",
             notches.DEFAULT_DOVETAIL_SLOPE)
        _add(obj, P + "Length", "NotchGap", "Corners",
             "Vertical gap left in each corner joint instead of full contact "
             "(ILBA 3.B.3 compression gap; Bjork's caulking space is about 10 mm). "
             "0 = scribed tight", 0.0)
        _add(obj, P + "Bool", "LongGroove", "Corners",
             "Lateral groove along each log's underside, scribed to the log below", True)
        _add(obj, P + "IntegerList", "GableWalls", "Roof",
             "Outer walls that carry a log gable (e.g. 1 and 3 for the short walls of the "
             "default rectangle); empty = no gables. Their neighbours are the eaves walls")
        _add(obj, P + "Angle", "RoofPitch", "Roof",
             "Roof pitch: gable logs are cut along roof planes rising at this angle from "
             "the top of the eaves walls", roof.DEFAULT_ROOF_PITCH)
        _add(obj, P + "Length", "GableOverhang", "Roof",
             "Purlins (and the roof) project this far past the gable's outer face",
             roof.DEFAULT_GABLE_OVERHANG)
        _add(obj, P + "Length", "EavesOverhang", "Roof",
             "Roof surface reaches this far past the eaves wall's outer face",
             roof.DEFAULT_EAVES_OVERHANG)
        _add(obj, P + "Integer", "PurlinCount", "Roof",
             "Side purlins (åsar) on each roof side between the eaves and the ridge",
             roof.DEFAULT_PURLIN_COUNT)
        _add(obj, P + "Length", "PurlinDiameter", "Roof", "Purlin diameter",
             roof.DEFAULT_PURLIN_DIAMETER)
        _add(obj, P + "Bool", "RidgePurlin", "Roof", "Ridge purlin (mönsås) at the apex", True)
        restoring = getattr(self, "_restoring", False)
        new_courses = "PurlinCourses" not in obj.PropertiesList
        _add(obj, P + "Integer", "PurlinCourses", "Roof",
             "Side purlins sit in the seams between gable courses, one every this many "
             "courses down from the ridge (no.wikipedia Åstak: most often every second "
             "log). 0 = PurlinCount evenly spaced", roof.DEFAULT_PURLIN_COURSES)
        if new_courses and restoring:
            obj.PurlinCourses = 0
        new_joint = "PurlinJoint" not in obj.PropertiesList
        _add(obj, P + "Enumeration", "PurlinJoint", "Roof",
             "How a purlin passes through the gable. Squared neck: the purlin is hewn to "
             "a rectangular neck where it passes the gable, in a rectangular cut-out "
             "spanning the course seam (Sjömar 1988, Fig. 98 C/D, hewn gable logs). "
             "Chamfered neck: top and bottom hewn to sloping flats (fasning), sitting in "
             "notches in the round gable logs above and below (Fig. 98 B). Whole purlin: "
             "gable logs scribed around the round purlin")
        _set_enum(obj, "PurlinJoint", list(PURLIN_JOINT_LABELS),
                  "Squared neck (Sjömar Fig. 98)")
        if new_joint and restoring:
            obj.PurlinJoint = "Whole purlin (scribed)"
        _add(obj, P + "Length", "PurlinNeckWidth", "Roof",
             "Neck width at the purlin axis; 0 = 0.5 x the purlin diameter (squared) or "
             "0.64 x (chamfered), chosen", 0.0)
        _add(obj, P + "Length", "PurlinNeckHeight", "Roof",
             "Neck height; 0 = 0.6 x the purlin diameter (squared) or 0.8 x (chamfered), "
             "chosen", 0.0)
        _add(obj, P + "Bool", "InteriorGables", "Roof",
             "Interior walls parallel to the gables rise into the roof as gables, cut to "
             "the roof planes (under rafters: to the rafters' undersides); the purlins pass "
             "through them like through the gables (Sjömar 1988 p. 152 and Fig. 98: purlins "
             "carried by the gables and a cross wall)", False)
        _add(obj, P + "Bool", "RafterBoards", "Roof",
             "With rafters: roof boards (tro) on top of them, running along the ridge "
             "(Sjömar 1988 p. 161: on rafter roofs the boards lie along the house)", False)
        _add(obj, P + "Bool", "RidgeBoards", "Roof",
             "Ridge boards (nockbrädor) along the ridge on top of the deck, one per roof "
             "face, cut plumb where they meet over the ridge; BoardThickness thick (size "
             "chosen)", False)
        _add(obj, P + "Length", "RidgeBoardWidth", "Roof",
             "Ridge board width up the slope (chosen)", 150.0)
        _add(obj, P + "Enumeration", "RoofDeck", "Roof",
             "Roof deck as separate solids. Boards: reistro from the eaves to the ridge "
             "on the purlins, let into the eaves log where it stands proud. Rafters: "
             "ås-sparrtak, rafters on the purlins with their tops flush with the gable "
             "top, the purlins one rafter depth lower (Andersson 2016 p. 128), notched "
             "into the eaves log")
        _set_enum(obj, "RoofDeck", list(ROOF_DECK_LABELS), "None")
        _add(obj, P + "Length", "BoardThickness", "Roof",
             "Roof board thickness (no.wikipedia Torvtak: preferably over 1.5 in, 35 mm)",
             roof.DEFAULT_BOARD_THICKNESS)
        _add(obj, P + "Length", "BoardWidth", "Roof", "Roof board width (chosen)", 150.0)
        _add(obj, P + "Length", "RafterWidth", "Roof", "Rafter width (chosen)", 75.0)
        _add(obj, P + "Length", "RafterHeight", "Roof", "Rafter depth (chosen)", 150.0)
        _add(obj, P + "Length", "RafterSpacing", "Roof",
             "Largest rafter centre distance (chosen)", 600.0)
        _add(obj, P + "IntegerList", "BeamWalls", "Floor",
             "Two parallel walls the floor joists and ceiling beams span between "
             "(e.g. 0 and 2, the long walls of the default rectangle)")
        _add(obj, P + "Bool", "FloorJoists", "Floor",
             "Floor joists (golvbjälkar) timbered in at a course seam of the bearing walls "
             "(Andersson 2016 p. 79: between courses 1 and 2)", False)
        _add(obj, P + "Integer", "JoistCourse", "Floor",
             "Joists centred on the seam above this course of the first bearing wall "
             "(0 = sill and course 1)", 0)
        _add(obj, P + "Length", "JoistWidth", "Floor", "Joist width (chosen)", 150.0)
        _add(obj, P + "Length", "JoistHeight", "Floor", "Joist depth (chosen)", 200.0)
        _add(obj, P + "Length", "JoistSpacing", "Floor",
             "Largest joist centre distance (Riksantikvaren: formerly 0.8 to 1.0 m)", 800.0)
        _add(obj, P + "Enumeration", "JoistEnds", "Floor",
             "Through: joist ends flush with the bearing walls' outer faces, visible "
             "outside (Andersson 2016 p. 70). Housed: they stop at the wall axis")
        _set_enum(obj, "JoistEnds", list(JOIST_END_LABELS), "Through (ends visible outside)")
        _add(obj, P + "Enumeration", "JoistJoint", "Floor",
             "How the floor joists are let into the bearing logs. Square housing, or a "
             "dovetail (laxstjärt) let in from above: one inch narrower at the neck on each "
             "side, full width at the end (Jonsson 2021, Figs. 30 to 34)")
        _set_enum(obj, "JoistJoint", list(JOIST_JOINT_LABELS), "Square housing")
        _add(obj, P + "Length", "JoistTailLength", "Floor",
             "Dovetail length from the joist end; 0 = half the bearing log's width (chosen)",
             0.0)
        _add(obj, P + "Length", "JoistTailTaper", "Floor",
             "Dovetail narrowing per side at the neck (Jonsson 2021: one inch)", 25.4)
        _add(obj, P + "Bool", "CeilingBeams", "Floor",
             "Ceiling / tie beams across the house at a course seam of the bearing walls "
             "(Sjömar 1988 p. 157: laid in under the top log)", False)
        _add(obj, P + "Integer", "CeilingCourse", "Floor",
             "Ceiling beams centred on the seam this many courses below the top of the "
             "first bearing wall (1 = under the top log)", 1)
        _add(obj, P + "Length", "CeilingWidth", "Floor", "Ceiling beam width (chosen)", 150.0)
        _add(obj, P + "Length", "CeilingHeight", "Floor", "Ceiling beam depth (chosen)", 200.0)
        _add(obj, P + "Length", "CeilingSpacing", "Floor",
             "Largest ceiling beam centre distance (chosen)", 800.0)
        _add(obj, P + "Bool", "FloorBoards", "Floor",
             "Floor boards on top of the floor joists, across them, between the walls' "
             "inner faces (Andersson 2016 pp. 70 to 71, the reference floor: "
             "'golvbrädorna ... är spikade på golvåsarna')", False)
        _add(obj, P + "Bool", "CeilingBoards", "Floor",
             "Boards on top of the ceiling beams (the ceiling, and the loft floor)", False)
        _add(obj, P + "Length", "FloorBoardThickness", "Floor",
             "Floor and ceiling board thickness (chosen: the roof boards' 35 mm)", 35.0)
        _add(obj, P + "Length", "FloorBoardWidth", "Floor",
             "Largest floor and ceiling board width (chosen)", 150.0)
        new_split = "SplitAtInteriorWalls" not in obj.PropertiesList
        _add(obj, P + "Bool", "SplitAtInteriorWalls", "Floor",
             "Interior walls running parallel to the joists and ceiling beams split the "
             "floor into bays: joists, beams and boards are laid out in each bay between "
             "the wall faces instead of running through the interior wall", True)
        if new_split and getattr(self, "_restoring", False):
            # Files saved before this property: joists kept their even spacing.
            obj.SplitAtInteriorWalls = False
        _add(obj, P + "Enumeration", "Foundation", "Floor",
             "Foundation below the base plane. Corner stones under every corner (Sjömar "
             "1988 p. 86); foundation wall under every wall, its outer face set back from "
             "the sill's (Fokus på tre 44: sill about 30 mm outside)")
        _set_enum(obj, "Foundation", list(FOUNDATION_LABELS), "None")
        _add(obj, P + "Length", "FoundationHeight", "Floor",
             "Foundation height below the base plane (Fokus på tre 44: sill at least "
             "0.3 m above ground)", 300.0)
        _add(obj, P + "Length", "FoundationSetback", "Floor",
             "The sill's outer face stands this far outside the foundation wall "
             "(Fokus på tre 44: about 30 mm)", 30.0)
        _add(obj, P + "Float", "SettlingAllowance", "Openings",
             "Settling allowance in percent of an opening's frame height: openings whose "
             "settling space is smaller are reported, and AutoSettling uses it. 3 = logs "
             "dried to about 20 % (Fokus på tre 44: 2.5 to 3 cm per metre; KNL-002: 3 %); "
             "6 = green logs (ILBA 5.A); 0 = no check", 3.0)
        _add(obj, P + "LinkList", "Openings", "Openings",
             "Door/window openings (Knut opening objects); they cut the walls")
        _add(obj, P + "Integer", "ActualLogCount", "Result", "Logs per wall", readonly=True)
        _add(obj, P + "Length", "ActualHeight", "Result",
             "Tallest wall top above the sill plane", readonly=True)
        _add(obj, P + "Length", "RidgeHeight", "Result",
             "Ridge (roof planes' apex) above the sill plane; 0 without gables", readonly=True)
        _add(obj, P + "StringList", "Warnings", "Result", "Layout warnings", readonly=True)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self._restoring = True
        try:
            self.setup(obj)
        finally:
            self._restoring = False

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        lay = layout_for(obj)
        plan = notch_plan_for(obj, lay)
        obj.ActualLogCount = lay.log_count
        obj.ActualHeight = lay.height
        r = lay.roof
        obj.RidgeHeight = (r.ridge_z - obj.BaseElevation.Value
                           if r is not None and r.ridge_z is not None else 0.0)
        warnings = list(lay.warnings) + list(plan.warnings)
        obj.Warnings = warnings
        for w in warnings:
            App.Console.PrintWarning(f"{obj.Label}: {w}\n")
        pts = plan_points(obj)
        z = obj.BaseElevation.Value
        vs = [App.Vector(x, y, z) for x, y in pts]
        if plan_closed(obj):
            vs.append(vs[0])
        edges = Part.makePolygon(vs).Edges
        for a, b in interior_walls(obj):
            edges.append(Part.makeLine(App.Vector(a[0], a[1], z), App.Vector(b[0], b[1], z)))
        obj.Shape = Part.Compound(edges)


def plan_points(obj):
    """Plan points and closedness for a wall set (from Base if linked)."""
    if obj.Base:
        shape = obj.Base.Shape
        if not shape.Wires:
            raise LayoutError(f"{obj.Base.Label} has no wire")
        wire = shape.Wires[0]
        return [(v.Point.x, v.Point.y) for v in wire.OrderedVertexes]
    return [(v.x, v.y) for v in obj.Points]


def plan_closed(obj):
    if obj.Base:
        return obj.Base.Shape.Wires[0].isClosed()
    return bool(obj.Closed)


def params_for(obj):
    by_height = obj.HeightMode == "WallHeight"
    mode = PROJECTION_LABELS.get(obj.ProjectionMode, PROJECTION_ILBA)
    return LogParams(
        diameter=obj.Diameter.Value,
        course_height=obj.CourseHeight.Value,
        log_count=None if by_height else obj.LogCount,
        wall_height=obj.WallHeight.Value if by_height else None,
        half_log_first=bool(obj.HalfLogFirst),
        projection=obj.Projection.Value if mode == PROJECTION_FIXED else None,
        projection_mode=mode,
        projection_factor=float(obj.ProjectionFactor),
        base=obj.BaseElevation.Value,
        profile_kind=PROFILE_LABELS.get(obj.Profile, PROFILE_ROUND),
        profile_width=obj.ProfileWidth.Value,
        profile_height=obj.ProfileHeight.Value or None,
        wane=bool(obj.Wane),
        inside_left=None if plan_closed(obj) else bool(obj.InsideLeft),
        tee_joint=TEE_LABELS.get(getattr(obj, "TeeJoint", "Through"), TEE_THROUGH),
        interior_section=INTERIOR_LABELS.get(getattr(obj, "InteriorSection", ""),
                                             INTERIOR_SAME),
        flush_corners=notches.flush_corners(
            notch_code(obj), PROFILE_LABELS.get(obj.Profile, PROFILE_ROUND)),
        settling_allowance=float(getattr(obj, "SettlingAllowance", 3.0)),
        gable_walls=tuple(getattr(obj, "GableWalls", []) or ()),
        roof_pitch=obj.RoofPitch.Value,
        gable_overhang=obj.GableOverhang.Value,
        eaves_overhang=obj.EavesOverhang.Value,
        purlin_count=int(obj.PurlinCount),
        purlin_diameter=obj.PurlinDiameter.Value,
        ridge_purlin=bool(obj.RidgePurlin),
        purlin_courses=int(getattr(obj, "PurlinCourses", 0)),
        purlin_joint=PURLIN_JOINT_LABELS.get(getattr(obj, "PurlinJoint", ""), "whole"),
        interior_gables=bool(getattr(obj, "InteriorGables", False)),
        rafter_boards=bool(getattr(obj, "RafterBoards", False)),
        purlin_neck_width=_val(obj, "PurlinNeckWidth", 0.0),
        purlin_neck_height=_val(obj, "PurlinNeckHeight", 0.0),
        roof_deck=ROOF_DECK_LABELS.get(getattr(obj, "RoofDeck", ""), "none"),
        board_thickness=_val(obj, "BoardThickness", 35.0),
        board_width=_val(obj, "BoardWidth", 150.0),
        rafter_width=_val(obj, "RafterWidth", 75.0),
        rafter_height=_val(obj, "RafterHeight", 150.0),
        rafter_spacing=_val(obj, "RafterSpacing", 600.0),
        beam_walls=tuple(getattr(obj, "BeamWalls", []) or ()),
        floor_joists=bool(getattr(obj, "FloorJoists", False)),
        joist_course=int(getattr(obj, "JoistCourse", 0)),
        joist_width=_val(obj, "JoistWidth", 150.0),
        joist_height=_val(obj, "JoistHeight", 200.0),
        joist_spacing=_val(obj, "JoistSpacing", 800.0),
        joist_ends=JOIST_END_LABELS.get(getattr(obj, "JoistEnds", ""), "through"),
        ceiling_beams=bool(getattr(obj, "CeilingBeams", False)),
        ceiling_course=int(getattr(obj, "CeilingCourse", 1)),
        ceiling_width=_val(obj, "CeilingWidth", 150.0),
        ceiling_height=_val(obj, "CeilingHeight", 200.0),
        ceiling_spacing=_val(obj, "CeilingSpacing", 800.0),
        floor_boards=bool(getattr(obj, "FloorBoards", False)),
        ceiling_boards=bool(getattr(obj, "CeilingBoards", False)),
        floor_board_thickness=_val(obj, "FloorBoardThickness", 35.0),
        floor_board_width=_val(obj, "FloorBoardWidth", 150.0),
        split_at_interior=bool(getattr(obj, "SplitAtInteriorWalls", False)),
        ridge_boards=bool(getattr(obj, "RidgeBoards", False)),
        ridge_board_width=_val(obj, "RidgeBoardWidth", 150.0),
        joist_joint=JOIST_JOINT_LABELS.get(getattr(obj, "JoistJoint", ""), "housed"),
        joist_tail_length=_val(obj, "JoistTailLength", 0.0),
        joist_tail_taper=_val(obj, "JoistTailTaper", 25.4),
        sill_kind=SILL_LABELS.get(getattr(obj, "SillType", ""), "same"),
        sill_diameter=_val(obj, "SillDiameter", 0.0),
        sill_height=_val(obj, "SillHeight", 0.0),
        sill_bottom_width=_val(obj, "SillBottomWidth", 0.0),
        sill_top_width=_val(obj, "SillTopWidth", 0.0),
        half_sill=bool(getattr(obj, "HalfSill", True)),
        foundation=FOUNDATION_LABELS.get(getattr(obj, "Foundation", ""), "none"),
        foundation_height=_val(obj, "FoundationHeight", 300.0),
        foundation_setback=_val(obj, "FoundationSetback", 30.0),
    )


def _val(obj, name, default):
    v = getattr(obj, name, None)
    return default if v is None else float(getattr(v, "Value", v))


def interior_walls(obj):
    pts = [(v.x, v.y) for v in getattr(obj, "InteriorWalls", []) or []]
    return [(pts[i], pts[i + 1]) for i in range(0, len(pts) - 1, 2)]


def layout_for(obj):
    return compute_layout(plan_points(obj), params_for(obj), closed=plan_closed(obj),
                          extra_walls=interior_walls(obj))


def notch_code(obj):
    return NOTCH_LABELS.get(obj.NotchType, notches.NOTCH_NONE)


def openings_for(obj, lay=None):
    """Every opening of ``obj`` as a resolved ``notches.Opening`` (offset from
    the wall start, absolute sill and frame height for the current layout)."""
    ops = [o for o in getattr(obj, "Openings", []) or [] if is_type(o, LogOpening)]
    if not ops:
        return []
    lay = lay or layout_for(obj)
    return [notches.resolve_opening(lay, opening_data(obj, o)) for o in ops]


#: LogOpening Anchor labels -> notches.ANCHOR_* codes.
ANCHOR_LABELS = {"Start corner": notches.ANCHOR_START,
                 "End corner": notches.ANCHOR_END,
                 "Wall centre": notches.ANCHOR_CENTRE}


def opening_data(wall_set, o):
    """``notches.Opening`` for a LogOpening object of ``wall_set``, as
    stored (anchor and courses not yet resolved against the layout)."""
    rate = -1.0
    if getattr(o, "AutoSettling", False):
        rate = float(getattr(wall_set, "SettlingAllowance", 3.0))
    return notches.Opening(
        wall=o.WallIndex, offset=o.Offset.Value, width=o.Width.Value,
        sill=o.SillHeight.Value, height=o.Height.Value,
        slot_width=o.SlotWidth.Value, slot_depth=o.SlotDepth.Value,
        name=o.Label, settling=o.SettlingSpace.Value if hasattr(o, "SettlingSpace") else 0.0,
        buck=o.BuckThickness.Value if hasattr(o, "BuckThickness") else 0.0,
        anchor=ANCHOR_LABELS.get(getattr(o, "Anchor", ""), notches.ANCHOR_START),
        sill_course=int(getattr(o, "SillCourse", -1)),
        head_course=int(getattr(o, "HeadCourse", -1)),
        settling_rate=rate)


def notch_plan_for(obj, lay=None):
    lay = lay or layout_for(obj)
    return notches.plan_notches(lay, notch_code(obj), long_groove=bool(obj.LongGroove),
                                notch_top_depth=obj.NotchTopDepth.Value,
                                neck_width_factor=float(obj.NeckWidthFactor),
                                notch_gap=obj.NotchGap.Value,
                                dovetail_slope=obj.DovetailSlope.Value,
                                openings=openings_for(obj, lay),
                                inhak_depth=obj.InhakDepth.Value)


# --------------------------------------------------------------------------
# Wall
# --------------------------------------------------------------------------


class LogWall:
    """One wall of a LogWallSet: a compound of one solid per log."""

    TYPE = "Knut::LogWall"

    def __init__(self, obj, wall_set, index):
        obj.Proxy = self
        self.setup(obj)
        obj.WallSet = wall_set
        obj.WallIndex = index

    def setup(self, obj):
        P = "App::Property"
        _add(obj, P + "Link", "WallSet", "Wall", "The wall set this wall belongs to")
        _add(obj, P + "Integer", "WallIndex", "Wall", "Plan segment index", readonly=True)
        _add(obj, P + "Bool", "HalfLogStart", "Result", "Wall starts with a half log",
             readonly=True)
        _add(obj, P + "Integer", "NumberOfLogs", "Result", "Logs in this wall", readonly=True)
        _add(obj, P + "Length", "AxisLength", "Result", "Axis length between corners",
             readonly=True)
        _add(obj, P + "Length", "LogLength", "Result", "Log length including projections",
             readonly=True)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        if not obj.WallSet:
            obj.Shape = Part.Shape()
            return
        lay = layout_for(obj.WallSet)
        if obj.WallIndex >= len(lay.walls):
            App.Console.PrintWarning(
                f"{obj.Label}: plan has only {len(lay.walls)} walls; run Knut sync\n"
            )
            obj.Shape = Part.Shape()
            return
        wall = lay.walls[obj.WallIndex]
        obj.HalfLogStart = wall.half_log_start
        obj.NumberOfLogs = len(wall.logs)
        obj.AxisLength = wall.axis_length
        obj.LogLength = wall.logs[0].length if wall.logs else 0.0
        plan = notch_plan_for(obj.WallSet, lay)
        by_key = {notches.key(lg): lg for lg in lay.all_logs}
        obj.Shape = geometry.wall_shape(wall, plan, by_key)


# --------------------------------------------------------------------------
# Roof (purlins)
# --------------------------------------------------------------------------


class LogRoof:
    """The purlins of a wall set's gable roof, optionally with the roof
    planes as thin reference faces. Created by ``sync_walls`` when the set
    has gable walls."""

    TYPE = "Knut::LogRoof"

    def __init__(self, obj, wall_set):
        obj.Proxy = self
        self.setup(obj)
        obj.WallSet = wall_set

    def setup(self, obj):
        P = "App::Property"
        _add(obj, P + "Link", "WallSet", "Roof", "The wall set whose roof this is")
        _add(obj, P + "Bool", "ShowRoofPlanes", "Roof",
             "Add the two roof planes (with the eaves and gable overhangs) as faces", False)
        _add(obj, P + "Integer", "NumberOfPurlins", "Result", "Purlins", readonly=True)
        _add(obj, P + "Length", "PurlinLength", "Result", "Purlin length", readonly=True)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        if not obj.WallSet:
            obj.Shape = Part.Shape()
            return
        lay = layout_for(obj.WallSet)
        r = lay.roof
        if r is None:
            obj.NumberOfPurlins = 0
            obj.PurlinLength = 0.0
            obj.Shape = Part.Shape()
            return
        plan = notch_plan_for(obj.WallSet, lay)
        by_key = {notches.key(lg): lg for lg in lay.all_logs}
        shapes = []
        for pu in r.purlins:
            shapes += geometry.notched_log_solid(pu, plan, by_key).Solids
        for m in r.deck:
            shapes.append(geometry.member_solid(m))
        obj.NumberOfPurlins = len(r.purlins)
        obj.PurlinLength = r.purlins[0].length if r.purlins else 0.0
        if obj.ShowRoofPlanes:
            shapes += geometry.roof_plane_faces(lay)
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()


# --------------------------------------------------------------------------
# Opening
# --------------------------------------------------------------------------

OPENING_KINDS = ["Door", "Window", "Opening"]
OFFSET_DOC = ("Position along the wall axis, measured as Anchor says (default: from the "
              "wall's start point to the near side of the opening)")


class LogOpening:
    """A door/window opening: plain data, listed in its wall set's Openings.

    It has no link back to the set (the set links to it), so editing it
    recomputes the set and then the walls, without a dependency cycle and
    without creating objects during recompute.
    """

    TYPE = "Knut::LogOpening"

    def __init__(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def setup(self, obj):
        P = "App::Property"
        _add(obj, P + "Enumeration", "Kind", "Opening", "Door, window or plain opening")
        _set_enum(obj, "Kind", OPENING_KINDS, "Window")
        _add(obj, P + "Integer", "WallIndex", "Opening", "Plan segment (wall) index", 0)
        _add(obj, P + "Enumeration", "Anchor", "Opening",
             "What Offset is measured from, so the opening follows wall length edits: "
             "Start corner (wall start point to the near jamb), End corner (wall end "
             "point back to the far jamb), Wall centre (wall middle to the opening's "
             "centre, positive towards the end)")
        _set_enum(obj, "Anchor", list(ANCHOR_LABELS), "Start corner")
        if "Offset" in obj.PropertiesList and \
                obj.getTypeIdOfProperty("Offset") == "App::PropertyLength":
            # Files before anchors stored a non-negative Length; a centre
            # anchor needs negative offsets. Same value, new type.
            v = obj.Offset.Value
            obj.removeProperty("Offset")
            _add(obj, P + "Distance", "Offset", "Opening", OFFSET_DOC, v)
        _add(obj, P + "Distance", "Offset", "Opening", OFFSET_DOC, 1000.0)
        _add(obj, P + "Length", "Width", "Opening", "Opening width", 900.0)
        _add(obj, P + "Integer", "SillCourse", "Opening",
             "-1: use SillHeight. Otherwise the opening starts at the underside of this "
             "course (0 = sill log), so it stays on a log edge when the course height or "
             "log count changes", -1)
        _add(obj, P + "Integer", "HeadCourse", "Opening",
             "-1: use Height. Otherwise the logs are sawn up to the top of this course "
             "and the frame height is that minus the settling space", -1)
        _add(obj, P + "Length", "SillHeight", "Opening",
             "Bottom of the opening above the base plane (0 for a door); ignored when "
             "SillCourse >= 0", 800.0)
        _add(obj, P + "Length", "Height", "Opening",
             "Frame height: the bucks run this high; the logs are sawn to Height + "
             "SettlingSpace. Ignored when HeadCourse >= 0", 1200.0)
        _add(obj, P + "Length", "SettlingSpace", "Opening",
             "Space left above the frame for the logs to settle into (ILBA 5.A). Used "
             "when AutoSettling is off", 0.0)
        _add(obj, P + "Bool", "AutoSettling", "Opening",
             "Settling space = the wall set's SettlingAllowance (percent) of Height", False)
        _add(obj, P + "Length", "BuckThickness", "Jamb",
             "Buck / T-beitski at each jamb as a separate solid: flange thickness lining "
             "the jamb, plus a comb filling the jamb slot; 0 = none. KNL-002: comb at least "
             "1/4 of the wall thickness and 45 x 45 mm", 0.0)
        _add(obj, P + "Length", "SlotWidth", "Jamb",
             "Width of the vertical slot (keyway) cut into each log end at both jambs "
             "for a spline or jamb post; 0 = none. Gott: 1 1/2 in (38 mm)", 0.0)
        _add(obj, P + "Length", "SlotDepth", "Jamb",
             "Depth of that slot into the log end. Gott: 4 in (102 mm)", 0.0)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        pass


def make_opening(wall_set, wall=0, offset=1000.0, width=900.0, sill=800.0, height=1200.0,
                 kind="Window", slot_width=0.0, slot_depth=0.0, recompute=True,
                 settling=0.0, auto_settling=False, buck=0.0, anchor="Start corner",
                 sill_course=-1, head_course=-1):
    """Add an opening to ``wall_set`` (outside recompute) and return it.
    ``anchor`` is an ``ANCHOR_LABELS`` key; ``sill_course``/``head_course``
    >= 0 tie the sill and head to courses instead of ``sill``/``height``."""
    doc = wall_set.Document
    o = doc.addObject("App::FeaturePython", "LogOpening")
    LogOpening(o)
    o.Kind = kind
    o.WallIndex = wall
    o.Offset = offset
    o.Width = width
    o.SillHeight = sill
    o.Height = height
    o.SlotWidth = slot_width
    o.SlotDepth = slot_depth
    o.SettlingSpace = settling
    o.AutoSettling = auto_settling
    o.BuckThickness = buck
    o.Anchor = anchor
    o.SillCourse = int(sill_course)
    o.HeadCourse = int(head_course)
    o.Label = f"{kind}{len(wall_set.Openings)}"
    if App.GuiUp:
        ViewProviderOpening(o.ViewObject)
    wall_set.Openings = list(wall_set.Openings) + [o]
    if buck > 0:
        sync_bucks(wall_set)
    if recompute:
        doc.recompute()
    return o


class LogBucks:
    """Bucks (T-beitski) of every opening of a wall set that has
    ``BuckThickness`` > 0, one solid per jamb. Depends on the set (and so on
    its openings); created by ``sync_bucks`` / ``sync_walls``."""

    TYPE = "Knut::LogBucks"

    def __init__(self, obj, wall_set):
        obj.Proxy = self
        self.setup(obj)
        obj.WallSet = wall_set

    def setup(self, obj):
        _add(obj, "App::PropertyLink", "WallSet", "Bucks", "The wall set whose openings these are")

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        shapes = []
        if obj.WallSet:
            lay = layout_for(obj.WallSet)
            for op in openings_for(obj.WallSet, lay):
                for poly, z0, z1 in notches.opening_bucks(lay, op):
                    vs = [App.Vector(x, y, z0) for x, y in poly]
                    face = Part.Face(Part.makePolygon(vs + [vs[0]]))
                    shapes.append(face.extrude(App.Vector(0, 0, z1 - z0)))
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()


def bucks_of(wall_set):
    bs = [o for o in wall_set.InList if is_type(o, LogBucks) and o.WallSet == wall_set]
    return bs[0] if bs else None


def sync_bucks(wall_set):
    """A LogBucks object exactly when some opening has a buck (outside recompute)."""
    want = any(getattr(o, "BuckThickness", None) is not None and o.BuckThickness.Value > 0
               for o in getattr(wall_set, "Openings", []) or [])
    b = bucks_of(wall_set)
    doc = wall_set.Document
    if want and b is None:
        b = doc.addObject("Part::FeaturePython", "LogBucks")
        LogBucks(b, wall_set)
        b.Label = f"{wall_set.Label}_Bucks"
        if App.GuiUp:
            ViewProviderLogWall(b.ViewObject)
            b.ViewObject.ShapeColor = (0.62, 0.42, 0.25)
    elif not want and b is not None:
        doc.removeObject(b.Name)
        b = None
    return b


class LogMembers:
    """Floor joists, ceiling beams and the foundation of a wall set, as
    separate solids (never cut; the logs they pass through are). Created by
    ``sync_walls`` when the set has any of them."""

    TYPE = "Knut::LogMembers"

    def __init__(self, obj, wall_set):
        obj.Proxy = self
        self.setup(obj)
        obj.WallSet = wall_set

    def setup(self, obj):
        P = "App::Property"
        _add(obj, P + "Link", "WallSet", "Members", "The wall set these belong to")
        _add(obj, P + "Integer", "NumberOfJoists", "Result", "Floor joists", readonly=True)
        _add(obj, P + "Integer", "NumberOfCeilingBeams", "Result", "Ceiling beams",
             readonly=True)

    def onDocumentRestored(self, obj):
        obj.Proxy = self
        self.setup(obj)

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads

    def execute(self, obj):
        ms = layout_for(obj.WallSet).members if obj.WallSet else []
        obj.NumberOfJoists = sum(1 for m in ms if m.kind == "joist")
        obj.NumberOfCeilingBeams = sum(1 for m in ms if m.kind == "ceiling beam")
        shapes = [geometry.member_solid(m) for m in ms]
        obj.Shape = Part.makeCompound(shapes) if shapes else Part.Shape()


def members_of(wall_set):
    ms = [o for o in wall_set.InList if is_type(o, LogMembers) and o.WallSet == wall_set]
    return ms[0] if ms else None


def sync_members(wall_set, lay=None):
    """A LogMembers object exactly when the layout has members (outside recompute)."""
    lay = lay or layout_for(wall_set)
    m = members_of(wall_set)
    doc = wall_set.Document
    if lay.members and m is None:
        m = doc.addObject("Part::FeaturePython", "LogMembers")
        LogMembers(m, wall_set)
        m.Label = f"{wall_set.Label}_Members"
        if App.GuiUp:
            ViewProviderLogWall(m.ViewObject)
            m.ViewObject.ShapeColor = (0.66, 0.47, 0.28)
    elif not lay.members and m is not None:
        doc.removeObject(m.Name)
        m = None
    return m


# --------------------------------------------------------------------------
# View providers (GUI only)
# --------------------------------------------------------------------------

WOOD = (0.76, 0.56, 0.33)
ICON_PATH = os.path.join(os.path.dirname(__file__), "resources", "icons", "knut.svg")


class ViewProviderLogWallSet:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def claimChildren(self):
        r = roof_of(self.Object)
        b = bucks_of(self.Object)
        m = members_of(self.Object)
        return walls_of(self.Object) + ([r] if r else []) + ([b] if b else []) + \
            ([m] if m else []) + \
            list(getattr(self.Object, "Openings", []) or [])

    def getIcon(self):
        return ICON_PATH

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderOpening:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def getIcon(self):
        return ICON_PATH

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


class ViewProviderLogWall:
    def __init__(self, vobj):
        vobj.Proxy = self

    def attach(self, vobj):
        self.Object = vobj.Object

    def dumps(self):
        return None

    def loads(self, state):
        return None

    __getstate__ = dumps
    __setstate__ = loads


# --------------------------------------------------------------------------
# Factory helpers
# --------------------------------------------------------------------------


def is_type(obj, cls):
    return getattr(getattr(obj, "Proxy", None), "TYPE", None) == cls.TYPE


def walls_of(wall_set):
    walls = [o for o in wall_set.InList if is_type(o, LogWall) and o.WallSet == wall_set]
    return sorted(walls, key=lambda o: o.WallIndex)


def roof_of(wall_set):
    rs = [o for o in wall_set.InList if is_type(o, LogRoof) and o.WallSet == wall_set]
    return rs[0] if rs else None


def sync_walls(wall_set):
    """Make sure there is exactly one LogWall per plan segment, and a LogRoof
    when the set has gable walls."""
    doc = wall_set.Document
    lay = layout_for(wall_set)
    n = len(lay.walls)
    r = roof_of(wall_set)
    if lay.roof is not None and r is None:
        r = doc.addObject("Part::FeaturePython", "LogRoof")
        LogRoof(r, wall_set)
        r.Label = f"{wall_set.Label}_Roof"
        if App.GuiUp:
            ViewProviderLogWall(r.ViewObject)
            r.ViewObject.ShapeColor = WOOD
    elif lay.roof is None and r is not None:
        doc.removeObject(r.Name)
    sync_bucks(wall_set)
    sync_members(wall_set, lay)
    walls = walls_of(wall_set)
    for w in walls[n:]:
        doc.removeObject(w.Name)
    for i in range(len(walls), n):
        w = doc.addObject("Part::FeaturePython", "LogWall")
        LogWall(w, wall_set, i)
        w.Label = f"{wall_set.Label}_Wall{i}"
        if App.GuiUp:
            ViewProviderLogWall(w.ViewObject)
            w.ViewObject.ShapeColor = WOOD
    return walls_of(wall_set)


def make_wall_set(points=None, base=None, closed=True, doc=None, interior=(), **params):
    """Create a LogWallSet plus its walls and recompute.

    ``params`` may set any LogWallSet property by name, e.g. Diameter=250,
    LogCount=12, HalfLogFirst=True.
    """
    doc = doc or App.ActiveDocument or App.newDocument("LogHouse")
    obj = doc.addObject("Part::FeaturePython", "LogWallSet")
    LogWallSet(obj)
    if base is not None:
        obj.Base = base
    else:
        pts = points if points is not None else rectangle(6000, 4000)
        obj.Points = [App.Vector(x, y, 0) for x, y in pts]
        obj.Closed = closed
    if interior:
        obj.InteriorWalls = [App.Vector(x, y, 0) for seg in interior for (x, y) in seg]
    for k, v in params.items():
        setattr(obj, k, v)
    if App.GuiUp:
        ViewProviderLogWallSet(obj.ViewObject)
        obj.ViewObject.LineColor = (0.2, 0.2, 0.2)
        obj.ViewObject.Visibility = False  # plan axis wire sits inside the logs
    doc.recompute()
    sync_walls(obj)
    doc.recompute()
    return obj


# --------------------------------------------------------------------------
# Log list (cut list)
# --------------------------------------------------------------------------


def log_list(wall_set):
    """Rows of ``cutlist.LogRow`` for every log and purlin of ``wall_set``,
    with stock length (extent of the finished pieces along the log axis)
    and net volume measured on the finished solids, then one row per
    member (joist, ceiling beam, rafter, roof board, buck)."""
    from . import cutlist

    lay = layout_for(wall_set)
    plan = notch_plan_for(wall_set, lay)
    by_key = {notches.key(lg): lg for lg in lay.all_logs}
    rows = cutlist.log_rows(lay, plan)
    logs = [lg for w in lay.walls for lg in w.logs] + lay.purlins
    for row, lg in zip(rows, logs):
        solids = geometry.notched_log_solid(lg, plan, by_key).Solids
        row.pieces = len(solids)
        row.net_volume = sum(s.Volume for s in solids)
        start, d, n = geometry._frame(lg)
        s = []
        for sol in solids:
            for e in sol.Edges:
                s += [(p - start).dot(d) for p in e.discretize(24)]
        row.stock_length = (max(s) - min(s)) if s else 0.0
    # Joists, ceiling beams, rafters, roof boards and bucks: never cut.
    rows += cutlist.member_rows(lay, openings_for(wall_set, lay))
    return rows


def write_log_list_csv(wall_set, path, rows=None):
    from . import cutlist

    rows = rows if rows is not None else log_list(wall_set)
    with open(path, "w", newline="", encoding="utf-8") as f:
        f.write(cutlist.to_csv(rows))
    return rows


def make_log_list_sheet(wall_set, rows=None, name="LogList"):
    """A Spreadsheet with the log list and the totals per diameter. Reuses a
    sheet with the same label, so running it again refreshes the list."""
    from . import cutlist

    doc = wall_set.Document
    rows = rows if rows is not None else log_list(wall_set)
    label = f"{wall_set.Label}_{name}"
    found = [o for o in doc.Objects if o.TypeId == "Spreadsheet::Sheet" and o.Label == label]
    sheet = found[0] if found else doc.addObject("Spreadsheet::Sheet", name)
    sheet.Label = label
    sheet.clearAll()

    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    def put(r, c, v):
        if isinstance(v, str):
            v = "'" + v
        sheet.set(f"{col(c)}{r}", str(v))

    table = cutlist.table(rows)
    for r, line in enumerate(table, start=1):
        for c, v in enumerate(line):
            put(r, c, v)
    r0 = len(table) + 2
    for c, h in enumerate(["diameter", "count", "total_length_m", "total_volume_m3",
                           "raw_volume_m3"]):
        put(r0, c, h)
    for i, t in enumerate(cutlist.totals(rows), start=1):
        for c, v in enumerate([t.diameter, t.count, round(t.length / 1000, 3),
                               round(t.volume / 1e9, 4), round(t.raw_volume / 1e9, 4)]):
            put(r0 + i, c, v)
    mt = cutlist.member_totals(rows)
    if mt:
        r1 = r0 + len(cutlist.totals(rows)) + 2
        for c, h in enumerate(cutlist.MEMBER_TOTAL_COLUMNS):
            put(r1, c, h)
        for i, line in enumerate(cutlist.member_total_lines(mt), start=1):
            for c, v in enumerate(line):
                put(r1 + i, c, v)
    doc.recompute()
    return sheet


# --------------------------------------------------------------------------
# BTLx export
# --------------------------------------------------------------------------


def btlx_parts(wall_set):
    """``btlx.PartExport`` for every log piece, purlin and sawn member.

    Pieces are measured on the finished solids: each solid of a log becomes
    a part whose stock runs over that solid's extent along the log axis
    (gable logs come out shorter, logs an opening passes through split)."""
    from . import btlx

    lay = layout_for(wall_set)
    plan = notch_plan_for(wall_set, lay)
    by_key = {notches.key(lg): lg for lg in lay.all_logs}
    pieces = {}
    for k, lg in by_key.items():
        start, d, n = geometry._frame(lg)
        rngs = []
        for sol in geometry.notched_log_solid(lg, plan, by_key).Solids:
            s = [(p - start).dot(d) for e in sol.Edges for p in e.discretize(24)]
            rngs.append((max(0.0, min(s)), min(lg.length, max(s))))
        pieces[k] = sorted(rngs)
    return btlx.export_parts(lay, plan, openings_for(wall_set, lay), pieces)


def export_btlx(wall_set, path, parts=None):
    """Write the wall set as a BTLx 2.3.1 file; returns the parts."""
    from . import btlx

    parts = parts if parts is not None else btlx_parts(wall_set)
    name = wall_set.Document.Label or wall_set.Label
    with open(path, "w", encoding="utf-8") as f:
        f.write(btlx.to_xml(name, parts))
    return parts


# --------------------------------------------------------------------------
# Knut house: a complete small cabin from a handful of parameters
# --------------------------------------------------------------------------

#: Sjömar 1988 p. 82: "Normalt brukar tröskelstocken vara den andra, tredje
#: eller fjärde stocken": the threshold log is the second log (course 1, the
#: sill being course 0); the door opening starts on top of it, above the
#: floor joists in the seam over the sill.
THRESHOLD_COURSE = 1


def _head_course(lay, wall, first_course, target_height, keep_above=2):
    """Index of the non-gable course whose top lies nearest ``target_height``
    above the underside of ``first_course``, leaving ``keep_above`` courses
    over it. Sill and head on log edges, so no thin residue is left (the
    logs above and below lose only their groove lips)."""
    logs = [lg for lg in lay.walls[wall].logs if not lg.gable]
    z0 = logs[first_course].bottom
    best = None
    for k in range(first_course, max(first_course + 1, len(logs) - keep_above)):
        d = abs(logs[k].top - z0 - target_height)
        if best is None or d < best[0]:
            best = (d, k)
    return best[1]


def _first_course_above(lay, wall, height):
    logs = [lg for lg in lay.walls[wall].logs if not lg.gable]
    base = lay.params.base
    for k, lg in enumerate(logs):
        if lg.bottom - base >= height - 1e-6:
            return k
    return len(logs) - 1


def make_knut_house(length=5000.0, width=4000.0, log_count=12, diameter=250.0,
                    course_height=235.0, pitch=27.0, interior_wall=False, doc=None,
                    **params):
    """A small cabin: Nordic knut corners, a hewn sill, a door standing on
    the second log (the threshold log) and two windows with bucks, log
    gables on the short walls with seam purlins, reistro and ridge boards,
    dovetailed floor joists with floor boards, ceiling beams under the top
    log with ceiling boards, and corner stones. ``interior_wall`` adds a
    log cross wall parallel to the gables, rising into the roof as a gable
    under the purlins (Sjömar p. 152), with a door in its middle.

    Walls run counter-clockwise from the origin: 0 (front, ``length``), 1
    (right gable), 2 (back), 3 (left gable), 4 (the interior wall). Openings
    are tied to a corner or a wall's centre and to courses (sill and head
    on log edges) with a 3 % settling space above the frame, so they follow
    edits. Further ``params`` override wall set properties (e.g.
    ``NotchType``). Returns the wall set.
    """
    doc = doc or App.ActiveDocument or App.newDocument("KnutHouse")
    from .layout import rectangle as _rect

    clear = notches.ILBA_OPENING_CLEARANCE + diameter / 2.0
    door_end = 1200.0 + 900.0
    interior = ()
    xi = None
    if interior_wall:
        xi = max(length / 2.0, door_end + clear + 100.0)
        if length - xi < 600.0:
            raise ValueError(f"a {length:.0f} mm long house has no room for an interior "
                             "wall beside the front door")
        interior = (((xi, 0.0), (xi, width)),)
    kw = dict(LogCount=int(log_count), Diameter=diameter, CourseHeight=course_height,
              NotchType="Nordic knut (rundknut)",
              SillType="Hewn trapezoid (Sjömar Fig. 42)",
              GableWalls=[1, 3], RoofPitch=pitch, RoofDeck="Boards on purlins (reistro)",
              RidgeBoards=True, BeamWalls=[0, 2], FloorJoists=True, FloorBoards=True,
              JoistJoint="Dovetail (laxstjärt, Jonsson 2021)", CeilingBeams=True,
              CeilingBoards=True, Foundation="Corner stones",
              InteriorGables=bool(interior_wall))
    kw.update(params)
    ws = make_wall_set(_rect(length, width), doc=doc, interior=interior, **kw)
    ws.Label = "KnutHouse"
    lay = layout_for(ws)
    slot, slot_depth, buck = 38.0, 100.0, 50.0  # Gott's spline slot; buck flange

    def add(kind, wall, anchor, offset, w, first_course, target):
        # Tied to a corner or the wall's middle and to courses (with the
        # settling space as a percentage), so the openings follow edits of
        # the length, width, course height and log count.
        make_opening(ws, wall=wall, anchor=anchor, offset=offset, width=w, kind=kind,
                     sill_course=first_course,
                     head_course=_head_course(lay, wall, first_course, target),
                     slot_width=slot, slot_depth=slot_depth, auto_settling=True,
                     buck=buck, recompute=False)

    add("Door", 0, "Start corner", 1200.0, 900.0, THRESHOLD_COURSE + 1, 1950.0)
    # Front window beside the door if it keeps ILBA 5.F's clearance (25.4 cm +
    # D/2 from the corner and from the interior wall), else in the back wall.
    if xi is not None:
        if length - xi >= 2 * clear + 1000.0:  # centred in the far room
            wall, anchor, off = 0, "End corner", (length - xi) / 2.0 - 500.0
        else:  # back wall, centred in the near room (wall 2 starts at x = length)
            wall, anchor, off = 2, "Start corner", length - xi / 2.0 - 500.0
    elif length - 1200.0 - 1000.0 >= door_end + 600.0:
        wall, anchor, off = 0, "End corner", 1200.0
    elif door_end + 600.0 + 1000.0 <= length - clear:
        wall, anchor, off = 0, "Start corner", door_end + 600.0
    else:
        wall, anchor, off = 2, "Wall centre", 0.0
    k = _first_course_above(lay, wall, 800.0)
    add("Window", wall, anchor, off, 1000.0, k, 1000.0)
    k1 = _first_course_above(lay, 1, 800.0)
    add("Window", 1, "Wall centre", 0.0, 1000.0, k1, 1000.0)
    if xi is not None:
        # Interior door: on the first log above the floor boards, centred.
        floor = max((m.z_range[1] for m in lay.members if m.kind == "floor board"),
                    default=lay.params.base)
        k4 = _first_course_above(lay, 4, floor - lay.params.base)
        add("Door", 4, "Wall centre", 0.0, 800.0, k4, 1900.0)
    doc.recompute()
    return ws
