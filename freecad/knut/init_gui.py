"""Knut workbench registration (loaded by FreeCAD as freecad.knut.init_gui)."""

import os

import FreeCADGui as Gui

ICON = os.path.join(os.path.dirname(__file__), "resources", "icons", "knut.svg")


class KnutWorkbench(Gui.Workbench):
    MenuText = "Knut"
    ToolTip = "Stacked log walls with automatic corners"
    Icon = ICON

    def Initialize(self):
        from . import commands  # noqa: F401  registers the commands

        cmds = ["Knut_LogWalls", "Knut_House", "Knut_Opening", "Knut_SyncWalls", "Knut_LogList",
                "Knut_ExportBTLx"]
        self.appendToolbar("Knut", cmds)
        self.appendMenu("Knut", cmds)

    def GetClassName(self):
        return "Gui::PythonWorkbench"


Gui.addWorkbench(KnutWorkbench())
