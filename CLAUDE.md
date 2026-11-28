# Knut Workbench: FreeCAD Workbench

## Scope
A workbench to help with stacked log house construction, specifically generating corner knot geometries automatically.

## Benchmarks
- **K3-Cottage**: commercial CAD/CAM, round-log/timber-frame/double-wall log construction. Parametric log profiles + automated corner joinery with a swappable notch-type parameter (round notch, dovetail, Norwegian lock, "warm corner"). Closest direct analog to this workbench's scope. `../FreeCAD-Knut-ref/K3-Cottage/`
- **cadwork**: log-homes module, round/D-log/oval profiles, automated lap/slot/dado, CNC export. Same vendor as Mortise's benchmark, extended to logs.
- **Hundegger CAMBIUM**: CAM-only, drives log-corner cutting on K2 machines; fabrication-end reference, not a design tool.
- `freecad.log_cabin` (Mark Penner): the one FreeCAD attempt with real stacked-log-wall logic (wall height/log count/half-log-start parametrization). Repos now inaccessible; known to have existed, nothing to pull from it directly.

## Development Pathway
1. **Stacked log wall generation** from a simple floor-plan-like input (wall height, log count, single profile). `freecad.log_cabin`'s known parametrization (height/log-count/half-log-start) is a reasonable minimal starting model to work from conceptually.
2. **Corner knot/notch geometry generation, automatic**: the core named functionality. K3-Cottage's swappable notch-type taxonomy (round notch, dovetail, Norwegian lock, warm corner) is the concrete reference to benchmark against. Structural literature (saddle-notch joints ~4x stiffer than dovetail) can help prioritize which notch types to build first.
3. **Log profile system** (broad-axe hewn, round-on-two-sides, square, round-on-all-sides) as a swappable parameter on the beam object, decoupled from wall-generation logic: matching cadwork/K3-Cottage's profile-driven approach.
4. **Corner joint families mapped across profile types**: a notch behaves differently on a round log vs. a squared one; this is the hardest integration point, tackled last once both the notch generator and profile system exist independently.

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
- **Known simplification (step 1, fixed in step 2):** logs in one wall overlapped vertically by `D - H` and crossing logs overlapped at corners. Each log solid is valid on its own; the wall shape is a compound, not a fused solid.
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

### Step 2 done (2026-11-28): automatic saddle notch + lateral groove (round logs)

**Code:**
- `notches.py` (pure Python): `plan_notches(layout, notch_type, long_groove)` returns a `NotchPlan` of `Cut(kind, upper, lower, s0, s1, corner)` per log plus ILBA warnings. Helpers: `groove_width = sqrt(D^2 - H^2)`, `groove_depth = D - H`, `saddle_depth = D - H/2` (= K3's `Height - HRow/2`), `saddle_uncut = H/2`, `notch_half_extent` (crossing footprint along the axis at any angle: `R_c/sin a + R_s|cot a|`), `extension_past_notch`. 16 pytest tests in `tests/test_notches.py` (31 total).
- `geometry.py`: `cut_tool` (cylinder segment of the lower raw log over `[s0, s1]`), `notched_log_solid` (one multi-tool `cut`), `signature` + `_CACHE` (see performance), `baked()` on everything assigned in `execute()`.
- `features.py`: `NotchType` enum = "Saddle (round notch)" (default) / "None (logs overlap)", mapped via `NOTCH_LABELS`; enum list is re-set on restore if it changed. New `LongGroove` (bool, default on) and `ProjectionFactor` (float, default 1.4, used when `AutoProjection`). Plan warnings are merged into `Warnings`.

**The one rule:** each cut subtracts the *raw* lower log from the upper log, never the reverse. Final(upper) is inside raw(upper) minus raw(lower), and final(lower) is inside raw(lower), so no pair can intersect. Grooves (same wall, one course apart, overlap `D - H`) and cups (crossing logs at a corner, `H/2` apart, overlap `D - H/2`) are the same operation. Same-elevation crossings (odd closed plan) are skipped with a warning. Half log at the bottom: never cut (nothing below it). Bottom whole log: cups only, no groove (sits on the sill). Top log: cups + groove, never a tool. Over/under comes from axis elevation, not from Corner order.

**Fit checks (non-blocking warnings, ILBA 2000):** groove width > 3/8 D (2.D.4) or < 63 mm (2.D.3), groove depth > D/4 (2.D.6), uncut at notch < D/3 (3.B.4), extension past the farthest notch edge < 230 mm (2.E.2). Defaults D 250 / H 220 / 1.4 D fail two: groove 119 mm wide (limit 94; H >= 232 fixes it) and extension 225 mm. Defaults deliberately unchanged: David's call.

**Performance (measured, 6 x 4 m, 48 logs):** a cylinder/cylinder cut costs ~0.15 s in OCCT regardless of log length or seam placement (tested); no Python-exposed parallel/glue option. Grooves are cheap (~3 ms). Uncached, notching took 15.6 s. Logs whose cuts are identical relative to their own elevation are congruent up to a Z translation, so `notched_log_solid` caches by that signature (bounded LRU, 512) and translates: 8 booleans for 48 logs, full rebuild 1.9 s; cost now scales with walls x distinct course types, not log count. Pairwise interference check in the test takes ~20 s (136 bbox-overlapping pairs).

**Verification:**
- `python3 -m pytest tests`: 31 passed.
- `tests/fc_notch_test.py` (FreeCAD 1.1.4 headless, `KNUT_NOTCH_OK`): positive control without notches overlaps 1.1 m^3 over 136 pairs; with saddle + groove 0.0000 mm^3 over all 136 overlapping pairs, every cut pair in contact (max gap 3e-13 mm), all 48 logs valid single-shell solids; point probes (cup hollow up to `D - H/2`, wood above, bottom log ungrooved, course 1 grooved, tops whole); warnings present; edit D 300 / H 280 / N 6 / factor 1.8, recompute: valid, zero interference, no warnings; save/reopen keeps NotchType, edit + recompute clean; 60/120 degree parallelogram: zero interference over 88 pairs.
- `fc_headless_test.py` still passes (L-shape check now ignores ILBA warnings). GUI: `knut_iso.png`, `knut_corner.png` (corner close-up), `knut_log_underside.png` (one log from below showing both cups and the groove), all looked at; copies in `docs/images/`.
- Flatpak FreeCAD has a private `/tmp`: scripts must live under the repo (e.g. `tests/out/`), not in the scratchpad.

**Research findings (sources in README):**
- Underside-only cup over a round lower log = ILBA "round notch" ("partial circle on the underside"); ILBA "saddle notch" is triangular (lower log hewn to a ridge). ILBA 3.A requires notches to be self-draining, but no clause says "underside" explicitly.
- Traditional Nordic rundknut/laft cuts **both** faces: an upper and a lower *hak* around a polygonal (usually hexagonal) neck (*knuthals* / *laftehals*); Björk 2021 gives one dimensioned example (D 220: widths 90 / 140 mm, sink D/2). "Novhals" is not a real term (no hits). So the built type is the North American round notch / K3 `hUp = 0`, not the Nordic knut.
- ILBA 3.B.1 wants notches concave across (15 to 35 mm relief so they bear on the scribed edges) and 3.B.3 a compression gap at the top of the notch; the model's cup is an exact scribe (full contact). Not modelled.
- "Saddle ~4x stiffer than dovetail": confirmed in substance by Pestka, Kłosowski, Krajewski 2025 (Constr. Build. Mater. 484, 141585), but for 1:2 scale **hewn** pine corners: dovetail (no projection) stiffness "at least four times lower" than saddle notch (with projection), ultimate load ~2x. Read from the abstract only.
- Norwegian lock (ru: "норвежский замок"): wedge-shaped notch on two-side-flattened logs plus hidden tongue; no dimensions found. "Warm corner" has no standard definition (GOST 30974-2002 lists root tenon "ВК" and dowelled butt joints; "warm corner" seems commercial).

**Not built (step 2 part 3):** no second notch type. The only clearly dimensioned round-log candidate is Björk's double-hak hexagonal-neck knut, from one thesis with one worked example; the same raw-tool rule extends to it (tool = lower log with its neck shaping applied, final = raw minus own neck shaping minus lower tools), so it slots in as a new `NOTCH_*` code plus a tool builder.

**Open questions:**
- Defaults: H 220 for D 250 breaks ILBA's groove width limit; projection 1.4 D gives 225 mm < 230 mm. Change defaults (e.g. H = 0.93 D, projection `D/2 + 230`) or keep K3/GOST? David's call.
- Notch relief/compression gap (ILBA 3.B.1/3.B.3) and settling: model as an allowance parameter (K3 has prHEIGHT/prDepth allowances)?
- K3's `hUp` (split the notch between the top of the lower log and the bottom of the upper) as a parameter, which also covers the Nordic double hak in a simple form.
- Extension warning uses the farthest notch edge (at the log side) for skewed corners; ILBA does not say which edge.
- The groove seam: the tool cylinder's seam edge shows as a line in the middle of the groove (cosmetic).

### Step 2b (2026-11-28): ILBA-compliant defaults (David's decision)

- `CourseHeight` default 220 -> **235** for D 250 (`layout.DEFAULT_COURSE_HEIGHT`). For equal round logs the ILBA window is `H >= D sqrt(1 - (3/8)^2) = 0.927 D` (2.D.4, 231.8 mm) and `H <= sqrt(D^2 - 63^2)` (2.D.3, 241.9 mm); 235 has margin both ways: groove 85 mm wide, 15 mm deep, H/2 = 117.5 uncut (>= D/3). 0.93 D = 232.5 would sit 0.7 mm from the width limit, so not used. CourseHeight stays an independent length (not a factor of D), as in K3.
- `ProjectionMode` enum replaces `AutoProjection`: "ILBA minimum" (default; per corner `notch_half_extent(D, D, angle) + 230`, i.e. `D/2 + 230` = 355 at 90 degrees, so 2.E.2 passes exactly also on skewed plans), "Factor of D" (`ProjectionFactor` x D, K3/GOST 1.4) and "Fixed" (`Projection`, default now 355). `notch_half_extent` and `ILBA_MIN_EXTENSION` moved to `layout.py` (re-exported by `notches`). `LogParams.projection_mode`; giving `projection` still means fixed.
- Migration: `LogWallSet.setup()` (also run from `onDocumentRestored`) converts an old `AutoProjection` (True -> "Factor of D", False -> "Fixed") and removes it. Old files keep their stored CourseHeight. `_set_enum()` re-sets enumeration lists on restore keeping the value. Fixtures `tests/data/step2_factor.FCStd` / `step2_fixed.FCStd` were saved by the step 2 code (commit 558b792) and are opened by `fc_headless_test.py`: mode migrated, CourseHeight 220 kept, log lengths 3700 / 3800 unchanged after recompute. `.gitignore` excepts `tests/data/*.FCStd`.
- Verification: pytest 36 passed (new: default projection = 355, angle-following ILBA projection, factor/fixed modes, default course height window, defaults give zero warnings square and 60/120). FreeCAD: default house `make_wall_set()` has `Warnings == []`, 136 overlapping pairs, 0.0000 mm^3 interference, all valid; old checks (H 220 + "Factor of D") still give the groove and extension warnings; headless, notch and GUI tests all OK.

### Step 2c (2026-11-28): generalised notch rule, K3 hUp, Nordic knut

**Generalised rule** (`notches.py` docstring): each log has own removals `R(L)` (`Neck`, `TopHak`), shaped `S(L) = raw(L) - R(L)`, and `final(L) = S(L) - union S(K)` over overlapping lower logs `K`. `final(lower)` is in `S(lower)`, `final(upper)` is outside it, so zero interference holds for any removals; removals chosen as part of the upper log's own shaped section keep full contact. Step 2 is the special case `R = {}`. In code: `NotchPlan.removals`, `NotchPlan.tool_removals(cut)` (lower log's removals inside the tool span), `geometry.cut_tool` subtracts them from the cylinder segment. Removal solids are built directly as prisms (`_section_prism`: box with hexagonal hole for `Neck`, clipped hexagon or circular segment for `TopHak`), so they cost no boolean. Signatures include removals relative to the log's z, so the translate cache still works.

**hUp** (`NotchTopDepth`, saddle only, default 0): lower log gets a `TopHak` = upper round section above `lower.top - hUp`; upper cup reaches only that level. Clamped to `[0, D - H/2]` with a warning; any `hUp > 0` warns about ILBA 3.A (cup on top holds water). Uncut wood at the corner stays `H/2` for any `hUp` (the cuts just move). Build is slower (11 s for a 4 x 3 m, 5 log house) because the round TopHak tools need curved booleans; Nordic (all flat) builds in 2.8 s.

**Nordic knut** (`NotchType` "Nordic knut (rundknut)", `NeckWidthFactor` default 0.64): research report from Björk 2021 (read fully by a subagent; PDF only via the DSpace bitstream API, the handle page has a bot wall), KNL-002, Treteknisk Fokus 44, sv.wikipedia Timring, KHM Laftehals. Key facts: hexagon top/bottom points are the groove edges on the log circle (`+-H/2`, width = groove width), middle width 140 for D 220; every log has över- and underhak; Björk's model is actually the *enkelhaksknut* (with tröskel and inhak), cut depths `U/2 -+ 5` with `U = H/2` (10 mm caulking space); his Fig. 32/33 sections match the model's hexagons straddling the joint. Model: `Neck` over the crossing footprint on every log at each corner; `TopHak` = upper crossing log's hexagon above the mid level between axes; the underhak follows from the rule. Not modelled: tröskel/inhak, caulking gap, groove stopping at the knut. KNL-002 wants groove >= 45 % D, ILBA <= 3/8 D: for Nordic a KNL warning is added, so the default house with Nordic has exactly that one warning. Full dimension table with stated/chosen flags in README.

**Verification:** pytest 40 passed (new: hUp removals/clamp, hexagon on circle and clipping, Nordic plan counts/levels/tool removals, KNL warning). `tests/fc_joint_test.py` (`KNUT_JOINT_OK`): hUp 40 and hUp clamped (132.5): valid, 0.0000 mm^3 over 52 pairs, max gap 5e-13 mm, probes (lower top cut at corner, round elsewhere, upper cup reaches the floor only); Nordic 4 x 3 m, 5 logs: valid, 0.0000 mm^3 over 52 pairs, gap 0, probes (neck narrower at mid height, upper hak to `z + H/4`, lower hak to `z - H/4`, crossing log hollow below the meeting level); NeckWidthFactor 0.75 + LogCount 4 edit; Nordic 60/120 parallelogram: valid, zero interference, contact. `tests/fc_gui_nordic.py` (`KNUT_GUI_NORDIC_OK`, xvfb): corner, exploded column, sections, single log; looked at and compared with Björk Figs. 4, 6, 32, 33 (README).

### Step 2d (2026-11-28): notch gap (ILBA 3.B.3 / Björk caulking space)

- `NotchGap` (Length, default 0). Rule extension: a tool may keep *less* of the lower log than the lower log actually lost (`TopHak.z_tool` above `TopHak.z_m`), never more, so interference stays impossible; the difference is the gap. Nordic and saddle-with-hUp: lower log cut to `z_m - g/2`, upper to `z_m + g/2`. Plain saddle (hUp 0): `Cut.gap` adds a crown crescent to the tool (lower circle lifted by g, above its top), so the cup opens g at the crown and still bears on its flanks. Warning when g > half the uncut wood (H/4).
- Default off: ILBA 3.B.3 wants a compression gap but its size was not checked in the text here; Björk's 10 mm is caulking space (filled with moss), not a model dimension. Relief across the notch (ILBA 3.B.1 concave profile, 15 to 35 mm) is not modelled.
- Verification: pytest 41 passed; `fc_joint_test.py`: Nordic gap 10 (zero interference, open space at the meeting level, wood 2 mm outside it on each side), saddle crown gap 10 (crown open 10 mm, flanks still in contact, distance 0), saddle hUp 40 + gap 10: all valid, zero interference.

### Step 2e (2026-11-28): CI and the cylinder seam

**CI** (`.github/workflows/test.yml`, not run on GitHub by me; David pushes): job `pytest` (Python 3.12, `python -m pytest -q tests`) and job `freecad`: official FreeCAD 1.1.4 AppImage (`FreeCAD_1.1.4-Linux-x86_64-py311.AppImage`), cached with `actions/cache@v6`, extracted with `--appimage-extract` (no FUSE), then `tests/run_appimage_tests.sh ./squashfs-root/usr/bin` (headless, notch, joint tests) and, after `apt-get install xvfb ...`, `tests/run_appimage_tests.sh ./squashfs-root/usr/bin --gui-only` (screenshots under `xvfb-run` with `QT_QPA_PLATFORM=xcb`). Actions versions checkout@v7 / setup-python@v7 / cache@v6 (v4/v5 use deprecated Node 20; coordinator verified these green on FreeCAD-Snapcheck). The runner script greps each test's own log in `tests/out/` for its marker, because freecadcmd exits 0 on exceptions.
- **Run locally against the same AppImage** (downloaded and extracted in the scratchpad): `tests/run_appimage_tests.sh <bin> --gui` all five markers OK in 5 min 38 s (hUp house 5.0 s there vs 11 s in the Flatpak); `--gui-only` OK. The AppImage runs natively, so `tests/out/` is shared with the host (no private /tmp). Not verified: the apt package list for Qt xcb on ubuntu-latest (my machine already has those libraries); if the GUI step fails on the runner, missing xcb libraries are the first suspect.

**Seam:** `geometry._cylinder()` builds every log and tool cylinder along Z and rotates it so the seam edge (local +X) points straight down. Horizontal logs now have their seam on the underside, and a tool's lowest line is never inside the log it cuts, so the line along the middle of each groove and along the top of walls is gone (checked in `knut_iso.png` and `knut_log_underside.png`, copies refreshed in `docs/images/`).
