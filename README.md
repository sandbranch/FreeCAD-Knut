# Knut

A FreeCAD workbench for stacked log construction (Swedish: *knut*, the
corner joint of a log building). It generates stacked round-log walls from a
floor plan and cuts the corner notches and lateral grooves automatically.

![6 x 4 m log wall set, 12 logs per wall](docs/images/knut_iso.png)

![Corner close-up: saddle notches](docs/images/knut_corner.png)

![One log from below: cups at the corners, lateral groove along the underside](docs/images/knut_log_underside.png)

## What it does today

* **Log walls** command: select a wire or sketch (closed or open), or select
  nothing to get a 6 x 4 m rectangle. It creates a `LogWallSet` holding the
  plan and the log parameters, plus one `LogWall` object per plan segment.
* Parameters on the wall set: `Diameter` (default 250 mm), `CourseHeight`
  (default 235 mm), `HeightMode` (`LogCount` or `WallHeight`), `LogCount`,
  `WallHeight`, `HalfLogFirst`, `ProjectionMode` / `ProjectionFactor` /
  `Projection`, `BaseElevation`. Change any of them and the walls rebuild.
* Walls meeting at a corner start half a course apart: every other wall
  begins with a half log (a log cut flat at the sill plane), so the logs of
  neighbouring walls cross over one another at the corners.
* Logs run past each corner by a projection (`ProjectionMode`). The
  default, *ILBA minimum*, is the shortest projection that leaves 230 mm
  past the notch edge (ILBA 2.E.2): `D/2 + 230` at a right angle, longer at
  skewed corners. *Factor of D* uses `ProjectionFactor` x the diameter (1.4,
  the value K3-Cottage quotes as recommended by GOST); *Fixed* uses
  `Projection`. Files saved before this option existed keep their
  projection (`AutoProjection` on becomes *Factor of D*, off becomes
  *Fixed*).
* **Corner notches** (`NotchType`): *Saddle (round notch)* cuts a cup in the
  underside of each upper log, scribed exactly to the crossing log below,
  whose top stays round. A downward cup cannot hold water. *None* leaves
  the logs overlapping as in step 1.
* **Lateral groove** (`LongGroove`): each log is grooved along its underside
  to the shape of the log below, so courses sit exactly `CourseHeight`
  apart. For equal round logs the groove is `D - H` deep and
  `sqrt(D^2 - H^2)` wide.
* After notching no two logs intersect (checked: zero common volume between
  every pair, crossing logs at corners and stacked logs alike, also on a
  60/120 degree plan), and every notched pair is in contact.
* Non-blocking warnings in the wall set's `Warnings` property when the
  geometry falls outside the ILBA Log Building Standards (2000): groove
  wider than 3/8 D or narrower than 63 mm, groove deeper than D/4, less than
  D/3 left uncut at the notch, or log extension under 230 mm past the notch
  edge. The defaults pass all of them. For equal round logs the groove
  rules put the course height between `0.927 D` (3/8 D width) and
  `sqrt(D^2 - 63^2)` (63 mm width), 231.8 to 241.9 mm for D 250; the
  default 235 mm gives an 85 mm wide, 15 mm deep groove and leaves 117.5 mm
  (more than D/3) uncut at the notch.

Not yet: other notch types (Nordic double-notched *knut* / *laft*, dovetail,
Norwegian lock), notch relief (ILBA's concave notch profile), log profiles
other than round, openings, taper, settling.

### How notching works

Every cut removes the *uncut* shape of the lower log of an overlapping pair
from the upper log, never the reverse. Each finished log is then its raw
shape minus every lower log it overlaps, so no finished pair can intersect.
One rule gives both the corner cups and the long grooves. Saddle tools are
only the part of the crossing log near the corner. Logs with the same cuts
relative to their own elevation (most courses of a wall) are built once and
translated: a 48 log house needs 8 booleans, and a full rebuild takes about
2 s instead of 15.6 s.

## Terms

| Term | Meaning here |
| --- | --- |
| Plan points | The wall axis crossings: log centre lines seen from above |
| Diameter | Log diameter `D` |
| Course height | Vertical distance between log axes in one wall, `H` (K3-Cottage `HRow`). Less than `D` in a scribe-fit wall, where each log is grooved to sit down over the one below |
| Half log | The bottom log of a wall that starts half a course lower, cut flat at the sill plane |
| Projection | How far a log runs past the corner axis crossing |
| Saddle / round notch | Cup in the underside of the upper log at a corner, fitting over the crossing log below. Depth `D - H/2` (K3-Cottage: `Height - HRow/2`, all cut on the bottom when `hUp = 0`) |
| Lateral (long) groove | Groove along a log's underside, scribed to the log below |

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
                            Diameter=250, CourseHeight=235, LogCount=12)
ws.LogCount = 14
App.ActiveDocument.recompute()
```

## Tests

```sh
python3 -m pytest tests          # layout core, no FreeCAD needed
tests/run_freecad_tests.sh       # headless FreeCAD (walls, notches) + xvfb screenshots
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

* K3-Cottage User Guide v7.2, "Profiles" and "Marking Notches": upper
  notch depth `hUp` ("if hUp = 0, the notch should be cut fully on the
  bottom"; total `Height - HRow/2`), "notch by shape", the list of joint
  types (insert, dovetail, lock, inclined trimming, root tongue).
* ILBA, *2000 Log Building Standards, Section A* (third party copy above):
  2.D.3 groove at least 6.3 cm wide; 2.D.4 at most 3/8 D; 2.D.6 depth at
  most 1/4 D; 3.A notches "self-draining"; 3.B.1 notches concave across,
  15 to 35 mm; 3.B.4 at least 1/3 of the diameter left uncut at a notch;
  3.B.5 dovetails exempt; 2.E.2 extensions at least 23 cm "measured from
  the edge of the notch to the end of the log overhang".
* ILBA glossary: "Round Notch: A notch in which the profile of the log
  exhibits the shape of a partial circle on the underside"; "Saddle Notch:
  Notch that is triangular in profile" (the lower log hewn to a ridge).
  https://cdn.shopify.com/s/files/1/0299/8488/2747/files/ilba-glossary-logbuilding-terms.pdf
* A. Björk, *Timmerknuten: ett grundrecept*, BA thesis, University of
  Gothenburg 2021, https://gupea.ub.gu.se/handle/2077/73949 : the Swedish
  knut has an upper and a lower *hak* around a hexagonal neck, the same for
  round and hewn logs; worked example D 220 mm, widths 90 and 140 mm, each
  log sinking D/2. Candidate for a second notch type.
* Kulturhistorisk museum (UiO), Nomina Rerum Mediaevalium, *Laftehals*:
  Norwegian/Swedish/Finnish names for the neck types (rundknut, 5- and
  6-sided necks, laxknut = dovetail).
  https://khm.uio.no/forskning/digitalt-feltmuseum/litteratur/nomina-rerum-mediaevalium/Laftehals.pdf
* GOST 30974-2002 (Russian corner joints, recommended): types "v chashku",
  "v oblo" (with lock groove), "v lapu" (no projection), root tenon.
  https://best-stroy.ru/storage/docs/pdf/gost-30974-2002.pdf
* A. Pestka, P. Kłosowski, M. Krajewski, *Research on traditional corner
  carpentry joints of log walls*, Construction and Building Materials 484
  (2025) 141585, doi:10.1016/j.conbuildmat.2025.141585: in 1:2 scale tests
  on hewn pine corners, dovetail stiffness was "at least four times lower"
  than saddle notch (with projections), ultimate load about two times
  lower. Read from the abstract only.

## License

LGPL-2.1-or-later, see `LICENSE`.
