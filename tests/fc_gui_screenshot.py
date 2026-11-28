"""Offscreen GUI check: register the workbench, run the Log walls command,
save isometric screenshots.

Run:
  QT_QPA_PLATFORM=offscreen flatpak run org.freecad.FreeCAD tests/fc_gui_screenshot.py
Log: tests/out/fc_gui_screenshot.txt (success marker KNUT_GUI_OK).
Images: tests/out/knut_iso.png, tests/out/knut_corner.png
"""
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
OUT = os.path.join(ROOT, "tests", "out")
os.makedirs(OUT, exist_ok=True)
out = open(os.path.join(OUT, "fc_gui_screenshot.txt"), "w")


def log(*a):
    out.write(" ".join(str(x) for x in a) + "\n")
    out.flush()


try:
    import FreeCAD as App
    import FreeCADGui as Gui
    import freecad

    if os.path.join(ROOT, "freecad") not in list(freecad.__path__):
        freecad.__path__.append(os.path.join(ROOT, "freecad"))
    import freecad.knut.init_gui  # noqa: F401  registers KnutWorkbench

    log("GuiUp", App.GuiUp)
    Gui.activateWorkbench("KnutWorkbench")
    log("workbench", Gui.activeWorkbench().name())
    doc = App.newDocument("KnutGui")
    Gui.runCommand("Knut_LogWalls")
    from freecad.knut import features

    ws = [o for o in doc.Objects if features.is_type(o, features.LogWallSet)][0]
    walls = features.walls_of(ws)
    log("walls", len(walls), "logs", sum(len(w.Shape.Solids) for w in walls),
        "height", ws.ActualHeight)
    log("tree children", [o.Name for o in ws.ViewObject.claimChildren()])
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())


def shoot():
    """Runs from the Qt event loop, once the main window exists."""
    try:
        log("getting view")
        mw = Gui.getMainWindow()
        mw.resize(1600, 1000)
        mw.showMaximized()
        for _ in range(5):
            Gui.updateGui()
        view = Gui.ActiveDocument.ActiveView
        view.setCameraType("Orthographic")
        view.viewIsometric()
        for _ in range(3):
            Gui.updateGui()
            view.fitAll()
        view.saveImage(os.path.join(OUT, "knut_iso.png"), 1600, 1000, "White")
        log("saved knut_iso.png")
        # Second angle, looking at the corner at x=6000, y=0 from outside.
        view.setCameraOrientation(
            App.Rotation(App.Vector(0, 0, 1), 30).multiply(
                App.Rotation(App.Vector(1, 0, 0), 60)).Q)
        for _ in range(3):
            Gui.updateGui()
            view.fitAll()
        view.saveImage(os.path.join(OUT, "knut_view2.png"), 1600, 1000, "White")
        log("saved knut_view2.png")

        from pivy import coin

        def look(name, target, eye, height, w=1600, h=1000):
            cam = view.getCameraNode()
            cam.position.setValue(coin.SbVec3f(*eye))
            cam.pointAt(coin.SbVec3f(*target), coin.SbVec3f(0, 0, 1))
            cam.height.setValue(height)
            for _ in range(3):
                Gui.updateGui()
            view.saveImage(os.path.join(OUT, name), w, h, "White")
            log("saved", name)

        # Close-up of the corner at (6000, 0), from outside and slightly above.
        look("knut_corner.png", (6000, 0, 900), (6000 + 6000, -6000, 4500), 2200)
        # One log on its own seen from below: wall 0, course 3 (cups at both
        # ends, groove along the underside). Hide everything else.
        for o in doc.Objects:
            o.ViewObject.Visibility = False
        lg = walls[0].Shape.Solids[3]
        part = doc.addObject("Part::Feature", "OneLog")
        part.Shape = lg
        part.ViewObject.ShapeColor = (0.76, 0.56, 0.33)
        doc.recompute()
        z = lg.BoundBox.ZMin
        look("knut_log_underside.png", (5600, 0, z), (5600 + 3000, -2500, z - 3500), 1300)
        log("KNUT_GUI_OK")
    except Exception:
        log("EXCEPTION")
        log(traceback.format_exc())
    out.close()
    os._exit(0)


from PySide import QtCore  # noqa: E402

QtCore.QTimer.singleShot(2000, shoot)
