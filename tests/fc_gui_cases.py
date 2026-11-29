"""GUI screenshots of profiles and later features (needs a real X server,
see run_freecad_tests.sh). Log: tests/out/fc_gui_cases.txt, marker
KNUT_GUI_CASES_OK. Images: tests/out/knut_<case>_*.png

KNUT_CASES (comma separated) limits the cases; default all.
"""
import os
import sys
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fc_util as U  # noqa: E402

log = U.Log("fc_gui_cases")
OUT = U.OUT

WOOD = (0.76, 0.56, 0.33)
PINK = (0.85, 0.55, 0.55)
ORANGE = (0.93, 0.72, 0.45)
BLUE = (0.55, 0.65, 0.85)


def cases():
    from freecad.knut.layout import rectangle
    rect = rectangle(3000, 2400)
    return {
        "round": dict(points=rect, kw=dict(LogCount=6)),
        "dlog": dict(points=rect, kw=dict(LogCount=6, Profile="D-log")),
        "twosided": dict(points=rect, kw=dict(LogCount=6, Profile="Round on two sides")),
        "square": dict(points=rect, kw=dict(LogCount=6, Profile="Square / hewn")),
        "squarewane": dict(points=rect, kw=dict(LogCount=6, Profile="Square / hewn",
                                                 Wane=True)),
        "dovetail": dict(points=rect, kw=dict(LogCount=6, Profile="Square / hewn",
                                               NotchType="Dovetail (full)"),
                         shots=["corner", "corner_in", "exploded"]),
        "halfdovetail": dict(points=rect, kw=dict(LogCount=6, Profile="Square / hewn",
                                                   NotchType="Half dovetail"),
                             shots=["corner", "corner_in", "exploded"]),
        "twosideddove": dict(points=rect, kw=dict(LogCount=6, Profile="Round on two sides",
                                                   NotchType="Dovetail (full)"),
                             shots=["corner", "exploded"]),
        "enkelhak": dict(points=rect, kw=dict(LogCount=6,
                                               NotchType="Enkelhaksknut (tröskel + inhak)"),
                         shots=["corner", "exploded", _log_above], lift=380),
        "enkelhakgap": dict(points=rect, kw=dict(LogCount=6, NotchGap=10,
                                                  NotchType="Enkelhaksknut (tröskel + inhak)"),
                            shots=["exploded", _log_above], lift=380),
        "openings": dict(points=rectangle(4000, 3000), kw=dict(LogCount=12),
                         after=_openings, shots=["iso", _door_closeup]),
        "tees": dict(points=rectangle(6000, 4000),
                     kw=dict(LogCount=6),
                     interior=[((3000, 0), (3000, 4000)), ((3000, 2000), (6000, 2000))],
                     shots=["iso", _tee_closeup], iso_height=6500),
        "gable": dict(points=rectangle(6000, 4000),
                      kw=dict(LogCount=8, GableWalls=[1, 3]),
                      shots=["iso", _gable_end, _gable_inside], iso_height=7000),
        "skewdove": dict(points=[(0, 0), (3000, 0), (3800, 1600), (800, 1600)],
                         kw=dict(LogCount=6, Profile="Square / hewn",
                                 NotchType="Dovetail (full)", DovetailSlope=10),
                         shots=["corner", "exploded"]),
        "blinddove": dict(points=rectangle(6000, 4000),
                          kw=dict(LogCount=6, Profile="Square / hewn",
                                  NotchType="Dovetail (full)", TeeJoint="Blind"),
                          interior=[((3000, 0), (3000, 4000))],
                          shots=[_blind_tee_column]),
        "bucks": dict(points=rectangle(6000, 4000), kw=dict(LogCount=12),
                      interior=[((3000, 0), (3000, 4000))], after=_interior_door,
                      shots=[_door_bucks]),
        "neck": dict(points=rectangle(6000, 4000), kw=dict(LogCount=8, GableWalls=[1, 3]),
                     shots=[_neck_closeup, _neck_purlin], iso_height=7000),
        "reistro": dict(points=rectangle(5000, 4000),
                        kw=dict(LogCount=6, GableWalls=[1, 3],
                                RoofDeck="Boards on purlins (reistro)"),
                        shots=["iso", _deck_section], iso_height=6500),
        "rafters": dict(points=rectangle(5000, 4000),
                        kw=dict(LogCount=6, GableWalls=[1, 3],
                                RoofDeck="Rafters on purlins (ås-sparrtak)"),
                        shots=["iso", _deck_section, _rafters_inside], iso_height=6500),
        "floor": dict(points=rectangle(6000, 4000),
                      kw=dict(LogCount=8, BeamWalls=[0, 2], FloorJoists=True,
                              CeilingBeams=True, Foundation="Foundation wall"),
                      shots=[_floor_cutaway, _joist_end], iso_height=6000),
        "dloginterior": dict(points=rectangle(6000, 4000), kw=dict(LogCount=5, Profile="D-log"),
                             interior=[((3000, 0), (3000, 4000))],
                             shots=[_dlog_interior_section]),
        "sill": dict(points=rectangle(4000, 3000),
                     kw=dict(LogCount=5, SillType="Hewn trapezoid (Sjömar Fig. 42)",
                             BeamWalls=[0, 2], FloorJoists=True,
                             JoistJoint="Dovetail (laxstjärt, Jonsson 2021)",
                             Foundation="Foundation wall"),
                     shots=["corner", _sill_section, _sill_dovetail]),
        "chamfer": dict(points=rectangle(6000, 4000),
                        kw=dict(LogCount=8, GableWalls=[1, 3],
                                PurlinJoint="Chamfered neck, round gable logs (Sjömar Fig. 98 B)"),
                        shots=[_neck_closeup]),
        "interiorgable": dict(points=rectangle(5000, 4000),
                              kw=dict(LogCount=6, GableWalls=[1, 3], InteriorGables=True,
                                      RoofDeck="Rafters on purlins (ås-sparrtak)",
                                      RafterBoards=True),
                              interior=[((2500, 0), (2500, 4000))],
                              shots=["iso", _interior_gable], iso_height=6500),
        "house": dict(points=rectangle(5000, 4000), kw={},
                      maker=lambda doc: __import__("freecad.knut.features",
                                                   fromlist=["x"]).make_knut_house(doc=doc),
                      shots=["iso", _house_front], iso_height=8000),
        "househall": dict(points=rectangle(5000, 4000), kw={},
                          maker=lambda doc: __import__(
                              "freecad.knut.features", fromlist=["x"]).make_knut_house(
                                  interior_wall=True, doc=doc),
                          shots=["iso", _house_cutaway], iso_height=8000),
        "teesblind": dict(points=rectangle(6000, 4000),
                          kw=dict(LogCount=6, TeeJoint="Blind"),
                          interior=[((3000, 0), (3000, 4000)), ((3000, 2000), (6000, 2000))],
                          shots=[_tee_closeup]),
    }


def _openings(doc, ws):
    from freecad.knut import features
    features.make_opening(ws, wall=0, offset=1500, width=900, sill=0, height=2000,
                          kind="Door", slot_width=38, slot_depth=100, recompute=False)
    features.make_opening(ws, wall=1, offset=1000, width=1000, sill=5 * 235 - 117.5 + 125,
                          height=4 * 235, slot_width=38, slot_depth=100, recompute=False)


def _log_above(doc, ws, look):
    """Wall 1, log 2 alone near corner 1, from above and outside: its upper
    hak with the troskel (threshold) and the inhak."""
    from freecad.knut import features
    w1 = features.walls_of(ws)[1]
    lg = w1.Shape.Solids[2]
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility = False
    p = doc.addObject("Part::Feature", "OneLog")
    p.Shape = lg
    p.ViewObject.ShapeColor = ORANGE
    doc.recompute()
    z = lg.BoundBox.Center.z
    look("log_above", (3000, 0, z), (3000 + 2500, 0 - 1800, z + 2800), 650)
    look("log_above_in", (3000, 0, z), (3000 - 2500, 0 - 1500, z + 2800), 650)
    doc.removeObject(p.Name)
    for o in doc.Objects:
        if o.ViewObject and features.is_type(o, features.LogWall):
            o.ViewObject.Visibility = True


def _blind_tee_column(doc, ws, look):
    """Host wall 0 and interior wall 4 near the tee, cut to a column and
    pulled apart course by course: the half dovetail tails on the interior
    logs and their housings in the host."""
    import Part
    from freecad.knut import features
    walls = features.walls_of(ws)
    box = Part.makeBox(700, 700, 4000, App.Vector(3000 - 350, -350, -10))
    col = [(s, PINK) for s in walls[0].Shape.Solids[1:4]] + \
          [(s, ORANGE) for s in walls[4].Shape.Solids[1:4]]
    col.sort(key=lambda t: t[0].BoundBox.ZMin)
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility = False
    shown, zs = [], []
    for k, (sh, colr) in enumerate(col):
        c = sh.common(box)
        c.translate(App.Vector(0, 0, k * 250))
        p = doc.addObject("Part::Feature", f"Bt{k}")
        p.Shape = c
        p.ViewObject.ShapeColor = colr
        shown.append(p)
        zs.append(c.BoundBox.Center.z)
    doc.recompute()
    zc = sum(zs) / len(zs)
    look("column", (3000, 0, zc), (3000 + 3000, 4000, zc + 2500), 2300)
    look("column_out", (3000, 0, zc), (3000 + 3500, -3500, zc + 2000), 2300)
    for p in shown:
        doc.removeObject(p.Name)
    for o in doc.Objects:
        if o.ViewObject and features.is_type(o, features.LogWall):
            o.ViewObject.Visibility = True


def _interior_door(doc, ws):
    from freecad.knut import features
    features.make_opening(ws, wall=4, offset=1500, width=1000, sill=0, height=2000,
                          kind="Door", slot_width=50, slot_depth=100, auto_settling=True,
                          buck=45, recompute=False)


def _door_bucks(doc, ws, look):
    """Door in the interior wall: bucks (darker) in the jamb slots, the
    settling space open above them."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    for w in walls[:4]:
        w.ViewObject.Visibility = False
    look("door", (3000, 2000, 1200), (3000 + 6000, 2000 - 2500, 2600), 3000)
    look("door_top", (3000, 1500, 2000), (3000 + 1500, 1500 - 1200, 2000 + 900), 900)
    for w in walls[:4]:
        w.ViewObject.Visibility = True


def _gable_end(doc, ws, look):
    """Gable wall 1 (x = 6000) from outside, square on: logs cut to the roof
    slope, purlins through the gable."""
    look("end", (6000, 2000, 2000), (6000 + 8000, 2000, 2000), 4200)


def _gable_inside(doc, ws, look):
    """Gable wall 1 from inside the house, eaves wall 0 hidden."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    walls[0].ViewObject.Visibility = False
    look("inside", (6000, 2000, 2200), (6000 - 5000, 2000 - 6000, 4500), 3800)
    walls[0].ViewObject.Visibility = True


def _section_view(doc, ws, keep, fname, target, eye, height, colour=None):
    """Show only the parts of every log, purlin and member inside ``keep``."""
    from freecad.knut import features
    objs = features.walls_of(ws)
    for o in (features.roof_of(ws), features.members_of(ws)):
        if o is not None:
            objs.append(o)
    shown = []
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility = False
    for i, o in enumerate(objs):
        c = o.Shape.common(keep)
        if c.isNull() or not c.Solids:
            continue
        p = doc.addObject("Part::Feature", f"Cut{i}")
        p.Shape = c
        p.ViewObject.ShapeColor = colour or o.ViewObject.ShapeColor
        shown.append(p)
    doc.recompute()
    yield
    for p in shown:
        doc.removeObject(p.Name)
    for o in objs:
        o.ViewObject.Visibility = True


def _neck_closeup(doc, ws, look):
    """A side purlin through gable 1, from outside and above: the round
    purlin runs on past the gable face, the gable logs fit its squared neck."""
    from freecad.knut import features
    lay = features.layout_for(ws)
    pu = [p for p, lab in zip(lay.roof.purlins, lay.roof.purlin_labels)
          if lab.startswith("side")][0]
    y, z = pu.start[1], pu.z
    look("outside", (6200, y, z), (6200 + 3000, y - 2500, z + 1500), 1300)
    # Pulled apart: the purlin lifted out of the gable.
    keep = Part.makeBox(1600, 1000, 1000, App.Vector(5500, y - 500, z - 500))
    roof = features.roof_of(ws)
    walls = features.walls_of(ws)
    for o in doc.Objects:
        if o.ViewObject:
            o.ViewObject.Visibility = False
    # Gable logs below the purlin axis stay, those above are lifted by 700,
    # the purlin by 350: the rectangular cut-out spans the course seam.
    low = [sh.common(keep) for sh in walls[1].Shape.Solids if sh.BoundBox.Center.z < z]
    high = [sh.common(keep) for sh in walls[1].Shape.Solids if sh.BoundBox.Center.z >= z]
    made = []
    for nm, shapes, lift, col in (("Low", low, 0, ORANGE), ("High", high, 700, PINK)):
        shapes = [q for q in shapes if q.Solids]
        if not shapes:
            continue
        c = Part.makeCompound(shapes)
        c.translate(App.Vector(0, 0, lift))
        o = doc.addObject("Part::Feature", "Gable" + nm)
        o.Shape = c
        o.ViewObject.ShapeColor = col
        made.append(o)
    b = doc.addObject("Part::Feature", "PurlinCut")
    sh = roof.Shape.common(keep)
    sh.translate(App.Vector(0, 0, 350))
    b.Shape = sh
    b.ViewObject.ShapeColor = BLUE
    made.append(b)
    doc.recompute()
    look("apart", (6000, y, z + 350), (6000 - 2500, y - 3000, z + 2000), 1900)
    for o in made:
        doc.removeObject(o.Name)
    for o in walls + [roof]:
        o.ViewObject.Visibility = True


def _neck_purlin(doc, ws, look):
    """The gable seen square on from outside, eaves walls hidden."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    look("gable", (6000, 2000, 2300), (6000 + 8000, 2000, 2300), 3600)


def _deck_section(doc, ws, look):
    """Section across the house at x = 2400 (between rafters for the boards
    case): eaves log, purlins, deck, gable not shown."""
    keep = Part.makeBox(150, 6000, 6000, App.Vector(2380, -1000, -10))
    for _ in _section_view(doc, ws, keep, "section", None, None, None):
        look("section", (2400, 200, 1500), (2400 - 6000, 200, 1500), 1300)
        look("section_all", (2400, 2000, 2000), (2400 - 6000, 2000, 2000), 3600)


def _rafters_inside(doc, ws, look):
    """From inside under the roof, eaves wall 0 and its gable hidden."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    walls[0].ViewObject.Visibility = False
    look("inside", (2500, 2000, 2200), (2500 - 4000, 2000 - 6000, 1200), 4200)
    walls[0].ViewObject.Visibility = True


def _interior_gable(doc, ws, look):
    """Eaves wall 0 and the roof hidden: the interior wall rising into the
    roof under the rafters, the purlins through it."""
    from freecad.knut import features
    lay = features.layout_for(ws)
    walls = features.walls_of(ws)
    roof = features.roof_of(ws)
    walls[0].ViewObject.Visibility = False
    # Show only the purlins of the roof object: a temporary copy.
    from freecad.knut import geometry, notches
    plan = features.notch_plan_for(ws, lay)
    by = {notches.key(lg): lg for lg in lay.all_logs}
    pur = Part.makeCompound([geometry.notched_log_solid(p, plan, by) for p in lay.roof.purlins])
    roof.ViewObject.Visibility = False
    o = doc.addObject("Part::Feature", "PurlinsOnly")
    o.Shape = pur
    o.ViewObject.ShapeColor = ORANGE
    doc.recompute()
    look("inside", (2500, 2000, 2000), (2500 - 3500, 2000 - 6500, 2600), 4200)
    doc.removeObject(o.Name)
    roof.ViewObject.Visibility = True
    walls[0].ViewObject.Visibility = True


def _house_front(doc, ws, look):
    """The Knut house from the front left: door and window wall, gable."""
    look("front", (2500, 2000, 2000), (2500 - 7000, 2000 - 9000, 5500), 8500)


def _house_cutaway(doc, ws, look):
    """Front wall and roof hidden: floor boards on the joists, the interior
    wall with its door rising into the roof as a gable, ceiling boards on
    the ceiling beams, the purlins through the gables."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    roof = features.roof_of(ws)
    walls[0].ViewObject.Visibility = False
    roof.ViewObject.Visibility = False
    look("cutaway", (2500, 2000, 1400), (2500 - 2500, 2000 - 8000, 3200), 5600)
    roof.ViewObject.Visibility = True
    walls[0].ViewObject.Visibility = True


def _floor_cutaway(doc, ws, look):
    """Wall 0 hidden: joists in the sill seam, ceiling beams under the top
    log, the foundation wall below."""
    from freecad.knut import features
    walls = features.walls_of(ws)
    walls[0].ViewObject.Visibility = False
    look("cutaway", (3000, 2000, 800), (3000 + 6000, 2000 - 7000, 5000), 6000)
    walls[0].ViewObject.Visibility = True


def _joist_end(doc, ws, look):
    """Section through one joist along its length at the bearing wall."""
    from freecad.knut import features
    lay = features.layout_for(ws)
    js = [m for m in lay.members if m.kind == "joist"]
    x = sum(q[0] for q in js[1].face) / 4
    look("end", (x, 0, 250), (x + 1500, -2500, 900), 1100)
    # Cut through the joist's centre plane, seen from the cut side.
    keep = Part.makeBox(4000, 1200, 2500, App.Vector(x - 4000, -600, -400))
    for _ in _section_view(doc, ws, keep, "joint", None, None, None):
        look("joint", (x, 0, 250), (x + 3000, 0, 250), 1000)


def _sill_section(doc, ws, look):
    """Section across wall 0 (the long wall) between two joists: the hewn
    trapezoid sill on the foundation wall, the courses above it."""
    from freecad.knut import features
    lay = features.layout_for(ws)
    js = [m for m in lay.members if m.kind == "joist"]
    x = (sum(q[0] for q in js[0].face) + sum(q[0] for q in js[1].face)) / 24
    keep = Part.makeBox(60, 1200, 2500, App.Vector(x - 30, -600, -400))
    for _ in _section_view(doc, ws, keep, "section", None, None, None):
        look("section", (x, 0, 400), (x - 5000, 0, 400), 1500)


def _sill_dovetail(doc, ws, look):
    """From above with everything over the sill seam cut away: the joist's
    dovetail ends let into the sill of wall 0."""
    from freecad.knut import features
    lay = features.layout_for(ws)
    w0 = lay.walls[0]
    seam = (w0.logs[0].z + w0.logs[1].z) / 2
    keep = Part.makeBox(6000, 5000, seam + 400 + 40, App.Vector(-1000, -1000, -400))
    js = [m for m in lay.members if m.kind == "joist"]
    x = sum(q[0] for q in js[1].face) / len(js[1].face)
    for _ in _section_view(doc, ws, keep, "dovetail", None, None, None):
        look("dovetail", (x, 0, seam), (x + 600, -900, seam + 3000), 900)


def _dlog_interior_section(doc, ws, look):
    """Section across walls 0 (outer, D-log) and 4 (interior, flat both
    sides) at y = 2000 and x = 1500."""
    keep = Part.makeBox(7000, 120, 3000, App.Vector(-500, 1940, -10))
    for _ in _section_view(doc, ws, keep, "section", None, None, None):
        look("section", (3000, 2000, 600), (3000, 2000 - 6000, 600), 1500)
        look("section_outer", (0, 2000, 600), (0, 2000 - 6000, 600), 1500)


def _door_closeup(doc, ws, look):
    look("door", (1950, 0, 1100), (1950 + 2500, -5000, 2600), 2600)


def _tee_closeup(doc, ws, look):
    look("junction", (3000, 0, 700), (3000 + 3000, -5000, 3500), 2400)
    look("junction_inside", (3000, 2000, 700), (3000 + 4000, 2000 - 2500, 4500), 2400)


try:
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part

    U.setup_path()
    import freecad.knut.init_gui  # noqa: F401
    from freecad.knut import features

    Gui.activateWorkbench("KnutWorkbench")
    want = [c for c in os.environ.get("KNUT_CASES", "").split(",") if c]
    CASES = {k: v for k, v in cases().items() if not want or k in want}
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())


def shoot():
    try:
        from pivy import coin

        mw = Gui.getMainWindow()
        mw.resize(1600, 1000)
        mw.showMaximized()
        for _ in range(5):
            Gui.updateGui()
        for name, case in CASES.items():
            doc = App.newDocument("Case_" + name)
            if case.get("maker"):
                ws = case["maker"](doc)
            else:
                ws = features.make_wall_set(case["points"], doc=doc,
                                            interior=case.get("interior", ()), **case["kw"])
            if case.get("after"):
                case["after"](doc, ws)
                doc.recompute()
            walls = features.walls_of(ws)
            log(name, "walls", len(walls), "warnings", list(ws.Warnings))
            from freecad.knut import features as _f
            if _f.bucks_of(ws) is not None:
                _f.bucks_of(ws).ViewObject.ShapeColor = (0.45, 0.28, 0.15)
            if _f.members_of(ws) is not None:
                _f.members_of(ws).ViewObject.ShapeColor = BLUE
            if _f.roof_of(ws) is not None:
                _f.roof_of(ws).ViewObject.ShapeColor = ORANGE
            Gui.updateGui()
            view = Gui.ActiveDocument.ActiveView
            view.setCameraType("Orthographic")

            def look(fname, target, eye, height):
                cam = view.getCameraNode()
                cam.position.setValue(coin.SbVec3f(*eye))
                cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
                cam.height.setValue(height)
                for _ in range(3):
                    Gui.updateGui()
                view.saveImage(os.path.join(OUT, f"knut_{name}_{fname}.png"), 1600, 1000,
                               "White")
                log("saved", f"knut_{name}_{fname}.png")

            for shot in case.get("shots", ["corner", "section"]):
                if shot == "corner":
                    cx, cy = case["points"][1]
                    look("corner", (cx, cy, 700), (cx + 5000, cy - 5000, 3500), 2200)
                elif shot == "corner_in":
                    # The same corner from the other face (wall 1 side, looking -y... +x)
                    cx, cy = case["points"][1]
                    look("corner_in", (cx, cy, 700), (cx + 6000, cy + 1500, 2500), 2200)
                elif shot == "exploded":
                    # Corner column of walls 0 and 1 cut to the corner, each piece
                    # lifted by its stacking order (cf. Bjork 2021 Fig. 6).
                    cx, cy = case["points"][1]
                    Rb = 450.0
                    box = Part.makeBox(2 * Rb, 2 * Rb, 4000, App.Vector(cx - Rb, cy - Rb, -10))
                    col = [(sh, PINK) for sh in walls[0].Shape.Solids[1:4]] + \
                          [(sh, ORANGE) for sh in walls[1].Shape.Solids[1:4]]
                    col.sort(key=lambda t: t[0].BoundBox.ZMin)
                    for o in doc.Objects:
                        if o.ViewObject:
                            o.ViewObject.Visibility = False
                    shown = []
                    zs = []
                    for k, (sh, colr) in enumerate(col):
                        c = sh.common(box)
                        c.translate(App.Vector(0, 0, k * case.get("lift", 200)))
                        p = doc.addObject("Part::Feature", f"Ex{k}")
                        p.Shape = c
                        p.ViewObject.ShapeColor = colr
                        shown.append(p)
                        zs.append(c.BoundBox.Center.z)
                    doc.recompute()
                    zc = sum(zs) / len(zs)
                    look("exploded", (cx, cy, zc), (cx + 4000, cy - 3000, zc + 2500),
                         case.get("exploded_height", 2000 if case.get("lift", 200) <= 200 else 2900))
                    for p in shown:
                        doc.removeObject(p.Name)
                    for o in doc.Objects:
                        if o.ViewObject and features.is_type(o, features.LogWall):
                            o.ViewObject.Visibility = True
                elif shot == "iso":
                    bb = ws.Shape.BoundBox
                    c = bb.Center
                    look("iso", (c.x, c.y, 800), (c.x + 9000, c.y - 9000, 7000),
                         case.get("iso_height", 4500))
                elif shot == "section":
                    # Wall 0 cut at its middle, seen along its axis: the stacked
                    # profiles with their grooves.
                    x0, y0 = case["points"][0]
                    x1, y1 = case["points"][1]
                    mx = (x0 + x1) / 2
                    keep = Part.makeBox(4000, 4000, 4000, App.Vector(mx, y0 - 2000, -10))
                    shapes = [s.common(keep) for s in walls[0].Shape.Solids]
                    for o in doc.Objects:
                        if o.ViewObject:
                            o.ViewObject.Visibility = False
                    shown = []
                    for i, s in enumerate(shapes):
                        p = doc.addObject("Part::Feature", f"Sec{i}")
                        p.Shape = s
                        p.ViewObject.ShapeColor = PINK if i % 2 else BLUE
                        shown.append(p)
                    doc.recompute()
                    zc = sum(s.BoundBox.Center.z for s in shapes) / len(shapes)
                    look("section", (mx, y0, zc), (mx - 5000, y0, zc), 1700)
                    for p in shown:
                        doc.removeObject(p.Name)
                    for o in doc.Objects:
                        if o.ViewObject and features.is_type(o, features.LogWall):
                            o.ViewObject.Visibility = True
                elif callable(shot):
                    shot(doc, ws, look)
            App.closeDocument(doc.Name)
        log("KNUT_GUI_CASES_OK")
    except Exception:
        log("EXCEPTION")
        log(traceback.format_exc())
    log.f.close()
    os._exit(0)


from PySide import QtCore  # noqa: E402

QtCore.QTimer.singleShot(2000, shoot)
