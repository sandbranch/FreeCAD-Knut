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


Gui.addCommand("Knut_LogWalls", LogWallsCommand())
Gui.addCommand("Knut_SyncWalls", SyncWallsCommand())
