"""Save the old-file fixture: run with the *old* code, from a git worktree.

    git worktree add tests/out/wt <old commit>
    cp tests/fc_legacy_save.py tests/out/wt/tests/
    flatpak run --command=FreeCADCmd org.freecad.FreeCAD tests/out/wt/tests/fc_legacy_save.py
    git worktree remove --force tests/out/wt

The script imports the workbench from the worktree it sits in and writes
``tests/data/legacy_<commit>.FCStd`` into the main repository (three levels
up), with every shape as the old code built it. ``fc_legacy_test.py`` opens
it with the current code, recomputes everything and compares solid for
solid. Output: tests/out/fc_legacy_save.txt, ends with KNUT_LEGACY_SAVED.
"""
import os
import subprocess
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
WT = os.path.dirname(HERE)
MAIN = os.path.dirname(os.path.dirname(os.path.dirname(WT)))
sys.path.insert(0, HERE)
import fc_util as U  # noqa: E402

log = U.Log("fc_legacy_save")
try:
    import FreeCAD as App

    U.setup_path()
    from freecad.knut import features

    try:
        rev = subprocess.check_output(["git", "-C", WT, "rev-parse", "--short", "HEAD"],
                                      text=True).strip()
    except Exception:
        rev = os.environ.get("KNUT_REV", "old")
    doc = App.newDocument("Legacy")
    # 1. The Knut house as the quick start made it (absolute openings).
    features.make_knut_house(doc=doc)
    # 2. A round saddle house with an interior wall parallel to the joists,
    #    joists and ceiling beams through it, rafters with boards on them,
    #    a window at an absolute offset and a door with auto settling.
    ws = features.make_wall_set(
        [(8000, 0), (14000, 0), (14000, 4000), (8000, 4000)], doc=doc,
        interior=(((10500, 0), (10500, 4000)),), LogCount=8,
        GableWalls=[1, 3], RoofDeck="Rafters on purlins (ås-sparrtak)", RafterBoards=True,
        BeamWalls=[0, 2], FloorJoists=True, CeilingBeams=True,
        SillType="Thicker round log", Foundation="Foundation wall")
    ws.Label = "SaddleHouse"
    features.make_opening(ws, wall=0, offset=3500, width=1000, sill=900, height=700,
                          slot_width=38, slot_depth=100, buck=40, recompute=False)
    features.make_opening(ws, wall=2, offset=1500, width=900, sill=300, height=1200,
                          kind="Door", auto_settling=True, recompute=False)
    doc.recompute()
    for o in doc.Objects:
        if hasattr(o, "Warnings"):
            log(o.Label, "warnings", list(o.Warnings))
    path = os.path.join(MAIN, "tests", "data", f"legacy_{rev}.FCStd")
    doc.saveAs(path)
    log("saved", path)
    log("KNUT_LEGACY_SAVED")
except Exception:
    log("EXCEPTION")
    log(traceback.format_exc())
log.f.close()
