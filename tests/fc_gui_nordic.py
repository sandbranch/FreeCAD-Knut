"""GUI screenshots of the Nordic knut (needs a real X server, see
run_freecad_tests.sh). Log: tests/out/fc_gui_nordic.txt, marker
KNUT_GUI_NORDIC_OK. Images: tests/out/knut_nordic_*.png
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)
out = open(os.path.join(OUT, "fc_gui_nordic.txt"), "w")
NOTCH = os.environ.get("KNUT_NOTCH", "Nordic knut (rundknut)")
PREFIX = os.environ.get("KNUT_PREFIX", "knut_nordic")


def log(*a):
    out.write(" ".join(str(x) for x in a) + "\n")
    out.flush()


try:
    import FreeCAD as App
    import FreeCADGui as Gui
    import Part
    import freecad

    if os.path.join(ROOT, "freecad") not in list(freecad.__path__):
        freecad.__path__.append(os.path.join(ROOT, "freecad"))
    import freecad.knut.init_gui  # noqa: F401
    from freecad.knut import features
    from freecad.knut.layout import rectangle

    Gui.activateWorkbench("KnutWorkbench")
    doc = App.newDocument("KnutNordicGui")
    ws = features.make_wall_set(rectangle(4000, 3000), doc=doc, LogCount=6, NotchType=NOTCH)
    walls = features.walls_of(ws)
    log("walls", len(walls), "warnings", list(ws.Warnings))
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())

PINK = (0.85, 0.55, 0.55)
ORANGE = (0.93, 0.72, 0.45)
BLUE = (0.55, 0.65, 0.85)


def shoot():
    try:
        mw = Gui.getMainWindow()
        mw.resize(1600, 1000)
        mw.showMaximized()
        for _ in range(5):
            Gui.updateGui()
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Perspective")
        from pivy import coin

        def look(name, target, eye, w=1600, h=1000):
            cam = view.getCameraNode()
            cam.position.setValue(coin.SbVec3f(*eye))
            cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
            for _ in range(3):
                Gui.updateGui()
            view.saveImage(os.path.join(OUT, name), w, h, "White")
            log("saved", name)

        view.setCameraType("Orthographic")

        def look_o(name, target, eye, height):
            cam = view.getCameraNode()
            cam.position.setValue(coin.SbVec3f(*eye))
            cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
            cam.height.setValue(height)
            for _ in range(3):
                Gui.updateGui()
            view.saveImage(os.path.join(OUT, name), 1600, 1000, "White")
            log("saved", name)

        cx, cy = 4000.0, 0.0  # corner 1
        # 1. Corner from outside, slightly above
        look_o(f"{PREFIX}_corner.png", (cx, cy, 800), (cx + 5000, cy - 5000, 3300), 1900)

        def show_only(shapes):
            for o in doc.Objects:
                if o.ViewObject:
                    o.ViewObject.Visibility = False
            objs = []
            for i, (s, col) in enumerate(shapes):
                p = doc.addObject("Part::Feature", f"Show{len(doc.Objects)}")
                p.Shape = s
                p.ViewObject.ShapeColor = col
                objs.append(p)
            doc.recompute()
            return objs

        def clear(objs):
            for p in objs:
                doc.removeObject(p.Name)

        R = 750.0
        box = Part.makeBox(2 * R, 2 * R, 3000, App.Vector(cx - R, cy - R, -10))
        w0, w1 = walls[0].Shape.Solids, walls[1].Shape.Solids

        # 2. Corner column pulled apart (cf. Bjork 2021 Fig. 6): logs 1 to 3
        # of wall 0 and logs 2, 3 of wall 1, each cut to the corner region
        # and lifted by its stacking order.
        column = sorted([(s, PINK) for s in w0[1:4]] + [(s, ORANGE) for s in w1[2:4]],
                        key=lambda t: t[0].BoundBox.ZMin)
        pieces = []
        for k, (s, col) in enumerate(column):
            c = s.common(box)
            c.translate(App.Vector(0, 0, k * 260))
            pieces.append((c, col))
        objs = show_only(pieces)
        zc = sum(p.BoundBox.Center.z for p, _ in pieces) / len(pieces)
        look_o(f"{PREFIX}_exploded.png", (cx, cy, zc), (cx + 4000, cy - 3000, zc + 2500), 2200)
        look_o(f"{PREFIX}_exploded_inside.png", (cx, cy, zc), (cx - 4000, cy + 3000, zc + 1800), 2200)
        clear(objs)

        # 3. Sections through the corner centre (cf. Bjork Figs. 32 and 33):
        # keep the half of the column on one side of a vertical plane.
        def half(solids_cols, keep):
            res = []
            for s, col in solids_cols:
                c = s.common(box).common(keep)
                if c.Volume > 1:
                    res.append((c, col))
            return res

        col_all = [(s, PINK if i % 2 else BLUE) for i, s in enumerate(w0[1:4])] + \
                  [(s, ORANGE) for s in w1[2:4]]
        keep_y = Part.makeBox(2 * R, R, 3000, App.Vector(cx - R, cy, -10))  # y >= cy
        objs = show_only(half(col_all, keep_y))
        look_o(f"{PREFIX}_section_along_wall0.png", (cx, cy, 900), (cx, cy - 5000, 900), 1300)
        clear(objs)
        col_all = [(s, PINK if i % 2 else BLUE) for i, s in enumerate(w1[1:4])] + \
                  [(s, ORANGE) for s in w0[2:4]]
        keep_x = Part.makeBox(R, 2 * R, 3000, App.Vector(cx, cy - R, -10))  # x >= cx
        objs = show_only(half(col_all, keep_x))
        look_o(f"{PREFIX}_section_along_wall1.png", (cx, cy, 900), (cx - 5000, cy, 900), 1300)
        clear(objs)

        # 4. One log on its own, from above and from below (wall 0, log 2)
        lg = w0[2]
        objs = show_only([(lg, ORANGE)])
        z = lg.BoundBox.Center.z
        look_o(f"{PREFIX}_log_above.png", (cx - 300, 0, z), (cx + 2500, -2500, z + 3000), 1100)
        look_o(f"{PREFIX}_log_below.png", (cx - 300, 0, z), (cx + 2500, -2500, z - 3000), 1100)
        look_o(f"{PREFIX}_log_end.png", (cx, 0, z), (cx + 5000, 0, z), 700)
        clear(objs)
        log("KNUT_GUI_NORDIC_OK")
    except Exception:
        log("EXCEPTION")
        log(traceback.format_exc())
    out.close()
    os._exit(0)


from PySide import QtCore  # noqa: E402

QtCore.QTimer.singleShot(2000, shoot)
