"""GUI commands."""

import FreeCAD as App
import FreeCADGui as Gui

from . import features
from .init_gui import ICON


class LogWallsCommand:
    """Create a log wall set from a selected wire/sketch, or a 6 x 4 m default."""

    def GetResources(self):
        return {
            "Pixmap": ICON,
            "MenuText": "Log walls",
            "ToolTip": "Stacked log walls along the selected wire or sketch "
            "(or a 6 x 4 m rectangle when nothing is selected)",
        }

    def IsActive(self):
        return True

    def Activated(self):
        doc = App.ActiveDocument or App.newDocument("LogHouse")
        base = None
        for sel in Gui.Selection.getSelection():
            if hasattr(sel, "Shape") and sel.Shape.Wires:
                base = sel
                break
        doc.openTransaction("Log walls")
        features.make_wall_set(base=base, doc=doc)
        doc.commitTransaction()


class KnutHouseCommand:
    """A complete small cabin (demo and starting point)."""

    def GetResources(self):
        return {"Pixmap": ICON, "MenuText": "Knut house",
                "ToolTip": "A complete small log cabin: Nordic knut corners, hewn sill, a door "
                "and two windows with bucks, log gables with purlins, roof and ridge boards, "
                "floor joists and boards, ceiling beams and boards, corner stones, optionally "
                "an interior wall with a door. Asks for length, width, log count, diameter, "
                "roof pitch and the interior wall; everything stays editable in the "
                "properties"}

    def IsActive(self):
        return True

    def Activated(self):
        vals = self._ask()
        if vals is None:
            return
        doc = App.ActiveDocument or App.newDocument("KnutHouse")
        doc.openTransaction("Knut house")
        features.make_knut_house(doc=doc, **vals)
        doc.commitTransaction()
        Gui.SendMsgToActiveView("ViewFit")
        Gui.activeDocument().activeView().viewIsometric()

    def _ask(self):
        try:
            from PySide import QtGui
        except ImportError:
            return {}
        d = QtGui.QDialog(Gui.getMainWindow())
        d.setWindowTitle("Knut house")
        form = QtGui.QFormLayout(d)
        boxes = {}
        for key, label, val, lo, hi, dec in (
                ("length", "Length (wall axes, mm)", 5000.0, 2500.0, 20000.0, 0),
                ("width", "Width (wall axes, mm)", 4000.0, 2500.0, 12000.0, 0),
                ("log_count", "Logs per wall", 12, 6, 40, 0),
                ("diameter", "Log diameter (mm)", 250.0, 150.0, 450.0, 0),
                ("pitch", "Roof pitch (degrees)", 27.0, 10.0, 60.0, 1)):
            b = QtGui.QSpinBox() if key == "log_count" else QtGui.QDoubleSpinBox()
            if key != "log_count":
                b.setDecimals(dec)
            b.setRange(lo, hi)
            b.setValue(val)
            form.addRow(label, b)
            boxes[key] = b
        inner = QtGui.QCheckBox()
        form.addRow("Interior wall with a door", inner)
        bb = QtGui.QDialogButtonBox(QtGui.QDialogButtonBox.Ok | QtGui.QDialogButtonBox.Cancel)
        bb.accepted.connect(d.accept)
        bb.rejected.connect(d.reject)
        form.addRow(bb)
        if not d.exec_():
            return None
        out = {k: b.value() for k, b in boxes.items()}
        out["interior_wall"] = inner.isChecked()
        # Course height for the diameter: ILBA window as for the default 235/250.
        out["course_height"] = round(out["diameter"] * 0.94, 1)
        return out


class SyncWallsCommand:
    """Add or remove wall objects after the plan's segment count changed."""

    def GetResources(self):
        return {"MenuText": "Sync walls with plan",
                "ToolTip": "One wall object per plan segment of the selected wall set"}

    def IsActive(self):
        return any(features.is_type(o, features.LogWallSet) for o in Gui.Selection.getSelection())

    def Activated(self):
        for o in Gui.Selection.getSelection():
            if features.is_type(o, features.LogWallSet):
                features.sync_walls(o)
        App.ActiveDocument.recompute()


class OpeningCommand:
    """Add a window opening to the selected wall (or wall set's wall 0)."""

    def GetResources(self):
        return {"MenuText": "Opening",
                "ToolTip": "Add a door/window opening to the selected log wall; edit its "
                "Kind, Anchor and Offset (from a corner or the wall centre), Width, "
                "SillHeight/Height or SillCourse/HeadCourse and jamb slot in the properties"}

    def _target(self):
        for o in Gui.Selection.getSelection():
            if features.is_type(o, features.LogWall) and o.WallSet:
                return o.WallSet, o.WallIndex
            if features.is_type(o, features.LogWallSet):
                return o, 0
        return None

    def IsActive(self):
        return self._target() is not None

    def Activated(self):
        ws, i = self._target()
        doc = ws.Document
        doc.openTransaction("Opening")
        features.make_opening(ws, wall=i)
        doc.commitTransaction()


class LogListCommand:
    """Log list (cut list) of the selected wall set as a spreadsheet and CSV."""

    def GetResources(self):
        return {"MenuText": "Log list",
                "ToolTip": "Per log: wall, course, length, profile, joints at each end, "
                "groove; totals per diameter. Creates or refreshes a spreadsheet and, if the "
                "document is saved, writes <document>_<wall set>_loglist.csv next to it"}

    def _sets(self):
        out = []
        for o in Gui.Selection.getSelection():
            if features.is_type(o, features.LogWall) and o.WallSet:
                o = o.WallSet
            if features.is_type(o, features.LogWallSet) and o not in out:
                out.append(o)
        return out

    def IsActive(self):
        return bool(self._sets())

    def Activated(self):
        import os

        for ws in self._sets():
            rows = features.log_list(ws)
            features.make_log_list_sheet(ws, rows)
            if ws.Document.FileName:
                base = os.path.splitext(ws.Document.FileName)[0]
                path = f"{base}_{ws.Label}_loglist.csv"
                features.write_log_list_csv(ws, path, rows)
                App.Console.PrintMessage(f"Log list written to {path}\n")


class ExportBTLxCommand(LogListCommand):
    """BTLx 2.3.1 file of the selected wall set (logs, purlins, members)."""

    def GetResources(self):
        return {"MenuText": "Export BTLx",
                "ToolTip": "Write <document>_<wall set>.btlx next to the saved document: "
                "one part per log piece, purlin and sawn member; roof cuts, square laps, "
                "purlin necks, housings and jamb slots as processings, everything else "
                "listed in each part's NotExported attribute"}

    def IsActive(self):
        return bool(self._sets()) and bool(App.ActiveDocument and App.ActiveDocument.FileName)

    def Activated(self):
        import os

        from . import btlx

        for ws in self._sets():
            base = os.path.splitext(ws.Document.FileName)[0]
            path = f"{base}_{ws.Label}.btlx"
            parts = features.export_btlx(ws, path)
            s = btlx.summary(parts)
            App.Console.PrintMessage(f"BTLx written to {path}: {s}\n")


Gui.addCommand("Knut_ExportBTLx", ExportBTLxCommand())
Gui.addCommand("Knut_LogList", LogListCommand())
Gui.addCommand("Knut_LogWalls", LogWallsCommand())
Gui.addCommand("Knut_House", KnutHouseCommand())
Gui.addCommand("Knut_Opening", OpeningCommand())
Gui.addCommand("Knut_SyncWalls", SyncWallsCommand())
