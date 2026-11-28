# Knut Workbench — FreeCAD Workbench

## Scope
A workbench to help with stacked log house construction, specifically generating corner knot geometries automatically.

## Benchmarks
- **K3-Cottage** — commercial CAD/CAM, round-log/timber-frame/double-wall log construction. Parametric log profiles + automated corner joinery with a swappable notch-type parameter (round notch, dovetail, Norwegian lock, "warm corner"). Closest direct analog to this workbench's scope. `../FreeCAD-Knut-ref/K3-Cottage/`
- **cadwork** — log-homes module, round/D-log/oval profiles, automated lap/slot/dado, CNC export. Same vendor as Mortise's benchmark, extended to logs.
- **Hundegger CAMBIUM** — CAM-only, drives log-corner cutting on K2 machines; fabrication-end reference, not a design tool.
- `freecad.log_cabin` (Mark Penner) — the one FreeCAD attempt with real stacked-log-wall logic (wall height/log count/half-log-start parametrization). Repos now inaccessible — known to have existed, nothing to pull from it directly.

## Development Pathway
1. **Stacked log wall generation** from a simple floor-plan-like input (wall height, log count, single profile). `freecad.log_cabin`'s known parametrization (height/log-count/half-log-start) is a reasonable minimal starting model to work from conceptually.
2. **Corner knot/notch geometry generation, automatic** — the core named functionality. K3-Cottage's swappable notch-type taxonomy (round notch, dovetail, Norwegian lock, warm corner) is the concrete reference to benchmark against. Structural literature (saddle-notch joints ~4x stiffer than dovetail) can help prioritize which notch types to build first.
3. **Log profile system** (broad-axe hewn, round-on-two-sides, square, round-on-all-sides) as a swappable parameter on the beam object, decoupled from wall-generation logic — matching cadwork/K3-Cottage's profile-driven approach.
4. **Corner joint families mapped across profile types** — a notch behaves differently on a round log vs. a squared one; this is the hardest integration point, tackled last once both the notch generator and profile system exist independently.

## Status

### Step 1 done (2026-11-28): stacked log walls from a plan

**Layout** (`freecad/knut/`):
- `layout.py`: pure Python core, no FreeCAD import. `compute_layout(points, LogParams, closed)` returns a `Layout` of `Wall`s, each with `Log` records (axis start/end in 3D including projection, elevation, `bottom_cut_z` for the half log, start/end corner ids) and `Corner`s (the two walls, turn angle, a reserved `notch` field). Tested by plain pytest (`tests/test_layout.py`, 15 tests).
- `geometry.py`: `Log` record to OCCT solid (cylinder, clipped flat by a box cut for half logs). The single place step 3 will dispatch on profile.
- `features.py`: `LogWallSet` (`Part::FeaturePython`, holds plan + all shared parameters; its Shape is the plan axis wire, hidden by default) and `LogWall` (`Part::FeaturePython`, one per plan segment, links to the set, Shape = compound of one solid per log). `make_wall_set()`, `sync_walls()`.
- `init_gui.py`, `commands.py`: `KnutWorkbench`, commands `Knut_LogWalls` (from selected wire/sketch, else 6 x 4 m rectangle) and `Knut_SyncWalls`.

**Geometry model and conventions:**
- Plan points are wall axis crossings (log centre lines from above), as K3-Cottage's wall reference points.
- Log `k` axis at `base + D/2 + (k - s/2) * H`; `s = 1` for half-log-start walls. Every log is clipped at the base plane, which turns the lowest log of a half-start wall into a flat-bottomed half log. Crossing walls therefore sit `H/2` apart (K3's "Shift of log courses").
- Every wall gets the same log count `N`, so whole-start walls top out at `D + (N-1)H` and half-start walls `H/2` lower. `WallHeight` mode picks the largest `N` whose tallest wall fits.
- Half-log starts alternate around the plan (`HalfLogFirst` flips parity). A closed plan with an odd number of walls necessarily has one corner where both walls share a parity: reported as a warning in `Warnings`, not an error. `LogParams.half_log_walls` allows explicit choice in the core (not yet exposed as a property).
- Projection past corners defaults to 1.4 x D (K3: "recommended by ... GOST"); free ends of open plans get no projection.
- **Known simplification:** logs in one wall overlap vertically by `D - H` (no lateral groove yet), and crossing logs overlap at corners (no notch yet). Each log solid is valid on its own; the wall shape is a compound, not a fused solid.
- Visible cosmetic: a thin dark line runs along the top of two walls in the screenshot. It persists with the plan wire hidden, so it is most likely the cylinder seam edge; not checked further.

**Architecture decisions:**
- One feature per wall, not per log: a 6 x 4 m house is ~50 logs, a real one several hundred, and per-log document objects would bloat the tree and recompute graph without giving the user anything to edit per log yet. Per-wall objects are what K3-Cottage edits (wall parameters, openings later) and can be hidden/selected individually. Logs stay individual solids inside the compound so step 2 can cut each one.
- Parameters live once on the set; walls recompute the whole layout themselves (microseconds, pure Python) rather than caching it, so nothing non-persistent has to survive save/reload. Verified: save, reopen, edit, recompute works.
- Plan segment count changes do not add/remove wall objects during recompute (unsafe in FreeCAD); a wall whose index no longer exists goes empty with a warning, and `Knut_SyncWalls` / `sync_walls()` fixes the count.
- Step 2 seam: `Corner` records + each log's `start_corner`/`end_corner` + elevations are enough to decide which log is over and cut notches per log; `NotchType` enum is already on the set. Step 3 seam: `LogParams.profile_kind` / `Profile` enum, `RoundProfile`, and `geometry.log_solid()`.

**Verification:**
- `python3 -m pytest tests`: 15 passed.
- `tests/run_freecad_tests.sh` (Flatpak FreeCAD 1.1.4): headless 6 x 4 m rectangle, 12 logs per wall: 4 walls, 48 log solids, all valid, height 2670 = 250 + 11 x 220, alternation F/T/F/T, wall 0 log length 6700, half log 140 mm high flat at z=0; edit LogCount/Diameter/CourseHeight then recompute (32 logs, 2120 high, nothing touched/invalid); WallHeight mode; L-shape plan + sync (6 walls, no warnings); save/reload/edit. GUI test registers the workbench, runs `Knut_LogWalls`, writes `tests/out/knut_iso.png` (copy in `docs/images/`), inspected by eye.

**Environment notes (worth keeping):**
- `freecad.knut` import in FreeCAD scripts: FreeCAD has already imported the `freecad` namespace package before the script runs, so `sys.path.insert` alone is not enough; append `<repo>/freecad` to `freecad.__path__`.
- **Offscreen GUI screenshots do not work in this Flatpak**: `QT_QPA_PLATFORM=offscreen` gives "QOpenGLWidget is not supported on this platform" / "No valid GL context found!" and `saveImage()` hangs forever (confirmed with a minimal Part::Box script). `xvfb-run -a -s "-screen 0 1920x1200x24" flatpak run org.freecad.FreeCAD script.py` works. Also resize/maximize the main window and `updateGui()` before `fitAll()`, otherwise the camera clips the model.
- `pkill -f <script name>` from a Bash tool call kills the tool's own shell (its command line contains the pattern).

**Sources checked (details in README):** K3-Cottage User Guide v7.2 (profile params HRow/Width/Height, half-log and shift of courses, 1.4 x width projection); US 4,034,527 (half logs top and bottom in two of four walls, adjacent courses offset half a log); ILBA glossary and 2000 Log Building Standards Section A (long groove <= 3/8 D, min 20 cm logs, log extensions >= 23 cm from notch edge); Vertex BD log wall docs (log height vs net height, half log, corner length). Not found: an authoritative formula for course height from diameter and groove depth; course height is therefore an independent parameter, as in K3.

**Open questions for steps 2 to 4:**
- Course height vs groove: K3 treats `HRow` as the key input and derives profile height; the lateral groove (step 2/3) should probably be derived from `D - H` and checked against ILBA's 3/8 D width limit.
- Projection default: 1.4 x D = 350 mm for D = 250 is below ILBA's 23 cm measured from the notch edge (125 + 230 = 355 mm). Decide whether the default follows ILBA (`D/2 + 230`) or K3/GOST, or warn.
- Notch geometry needs the over/under relation per corner; at the top, the last whole-start log sits over the last half-start log. K3's "Top log halved" (flat top to level walls) is reserved as `Log.top_cut_z` but not built.
- Taper (butt/tip alternation) and settling allowance are not modelled; both matter for real scribe-fit walls.
- Non-orthogonal corners: layout handles any angle, but notches will need the angle (`Corner.angle_deg` is there).
- T-junctions (interior walls) and openings are out of the current plan model (single polyline).
- License: LICENSE/package.xml copy FreeCAD-PushPull's LGPL-2.1-or-later; confirm.
