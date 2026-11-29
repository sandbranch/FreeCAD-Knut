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
                "Kind, Offset, Width, SillHeight, Height and jamb slot in the properties"}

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
Gui.addCommand("Knut_Opening", OpeningCommand())
Gui.addCommand("Knut_SyncWalls", SyncWallsCommand())
