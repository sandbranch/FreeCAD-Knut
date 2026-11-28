# Knut

A FreeCAD workbench for stacked log construction (Swedish: *knut*, the
corner joint of a log building). The goal is automatic corner notches; this
first version generates the stacked log walls the notches will be cut into.

![6 x 4 m log wall set, 12 logs per wall](docs/images/knut_iso.png)

## What it does today (step 1)

* **Log walls** command: select a wire or sketch (closed or open), or select
  nothing to get a 6 x 4 m rectangle. It creates a `LogWallSet` holding the
  plan and the log parameters, plus one `LogWall` object per plan segment.
* Parameters on the wall set: `Diameter`, `CourseHeight`, `HeightMode`
  (`LogCount` or `WallHeight`), `LogCount`, `WallHeight`, `HalfLogFirst`,
  `AutoProjection` / `Projection`, `BaseElevation`. Change any of them and
  the walls rebuild.
* Walls meeting at a corner start half a course apart: every other wall
  begins with a half log (a log cut flat at the sill plane), so the logs of
  neighbouring walls cross over one another at the corners.
* Logs run past each corner by a projection, by default 1.4 x the diameter
  (the value K3-Cottage quotes as recommended by GOST).

Not yet: corner notches (crossing logs simply overlap for now), log
profiles other than round, openings, taper, settling.

## Terms

| Term | Meaning here |
| --- | --- |
| Plan points | The wall axis crossings: log centre lines seen from above |
| Diameter | Log diameter `D` |
| Course height | Vertical distance between log axes in one wall, `H` (K3-Cottage `HRow`). Less than `D` in a scribe-fit wall, where each log is grooved to sit down over the one below |
| Half log | The bottom log of a wall that starts half a course lower, cut flat at the sill plane |
| Projection | How far a log runs past the corner axis crossing |

Wall height is `D + (N - 1) * H` for walls starting with a whole log, and
half a course less for walls starting with a half log.

## Install (development)

Clone into your FreeCAD `Mod` folder. The workbench uses FreeCAD's namespace
layout (`freecad/knut/init_gui.py`). Note: in the Flatpak build on the
author's machine the Mod folder scan did not pick up a hand-placed addon (see
FreeCAD-PushPull's notes), so for development:

```python
import sys, freecad
freecad.__path__.append("/path/to/FreeCAD-Knut/freecad")
import freecad.knut.init_gui
```

Scripting:

```python
from freecad.knut import features
ws = features.make_wall_set([(0, 0), (6000, 0), (6000, 4000), (0, 4000)],
                            Diameter=250, CourseHeight=220, LogCount=12)
ws.LogCount = 14
App.ActiveDocument.recompute()
```

## Tests

```sh
python3 -m pytest tests          # layout core, no FreeCAD needed
tests/run_freecad_tests.sh       # headless FreeCAD + offscreen screenshot
```

## Sources

* GeoS, *K3-Cottage User Guide v7.2* (2015): profile parameters (Width =
  log diameter, HRow = log course height as "the key parameter", profile
  height), "Bottom log halved" / "Add first half-log automatically", "Shift
  of log courses" by half a course, projection recommended at 1.4 x width.
* US patent 4,034,527, *Log cabin construction*: "in two of the four walls,
  half logs ... will be required at the top and bottom for starting and
  finishing"; courses on adjacent sides offset "by the width of one half a
  log". https://patents.google.com/patent/US4034527
* ILBA, *Glossary of Log Building Terms* (From Land to Lockup reprint):
  course, lateral groove, scribe, scribe-fit, sill log.
* ILBA, *2000 Log Building Standards, Section A* (for residential,
  handcrafted, interlocking, scribe-fit construction; third party copy):
  2.D.4 long groove at most 3/8 of the log diameter; 2.A.1 and 2.C.1 wall
  and sill logs at least 20 cm; 2.E.2 log extensions at least 23 cm measured
  from the notch edge (dovetails exempt).
  https://www.slideshare.net/slideshow/ilbastandards/19334013
* Vertex BD log wall documentation: separate "log height" and "log net
  height"; "the bottom log of a wall may be a half log"; corner length.
  https://docs.vertex.fi/bd2024en/html/bd/log/log_main/log2a.html

## License

LGPL-2.1-or-later, see `LICENSE`.
