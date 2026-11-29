# Knut

A FreeCAD workbench for stacked log construction (Swedish: *knut*, the
corner joint of a log building). It generates stacked log walls from a
floor plan and cuts the corner notches and lateral grooves automatically,
for round, D-log, two-sided and square/hewn logs, with doors, windows and
interior walls.

![6 x 4 m log wall set, 12 logs per wall](docs/images/knut_iso.png)

![Corner close-up: saddle notches](docs/images/knut_corner.png)

![One log from below: cups at the corners, lateral groove along the underside](docs/images/knut_log_underside.png)

![Profiles: round, D-log, round on two sides, square / hewn with and without wane; insets are sections through one wall](docs/images/knut_profiles.png)

## User guide: a first house in five minutes

![Knut house quick start: Nordic knut, hewn sill, door and windows with bucks, log gables, purlins, roof and ridge boards, floor joists, corner stones](docs/images/knut_house_iso.png)

1. **Make a house.** Switch to the *Knut* workbench and press *Knut
   house*. The dialog asks for six things: length and width (between the
   wall axes, i.e. the log centre lines), logs per wall, log diameter,
   roof pitch and whether you want an interior wall. The course height is
   set to 0.94 x the diameter, inside ILBA's groove window. You get a
   `KnutHouse` wall set with one object per wall, a roof object (gable
   logs, purlins, roof boards, ridge boards), a members object (floor
   joists, floor boards, ceiling beams, ceiling boards, corner stones),
   the bucks and one object per door and window.
2. **Look inside.** Hide the front wall (`KnutHouse_Wall0`, Space) and the
   roof object: the floor boards lie on dovetailed joists in the seam over
   the sill, the ceiling boards on beams under the top log. With the
   interior wall, the joists and boards are laid in two bays, the cross
   wall rises into the roof as a gable with the purlins through it, and
   its door starts on the first log above the floor.

   ![Knut house with an interior wall](docs/images/knut_househall_iso.png)

   ![Front wall and roof hidden: floor boards on the joists, the interior wall with its door, ceiling boards on the ceiling beams (the posts standing in front are the bucks of the hidden front door and window)](docs/images/knut_househall_cutaway.png)

3. **Edit it.** Select `KnutHouse` and change properties: `LogCount`,
   `CourseHeight`, `Diameter`, `NotchType`, `RoofPitch`, `Points` (the
   plan corners) and so on; everything rebuilds. The doors and windows
   follow: each is tied to a corner or a wall's centre (`Anchor`,
   `Offset`) and to courses (`SillCourse`, `HeadCourse`), so a longer
   wall keeps the window 1200 mm from its corner and a new course height
   keeps sills and heads on log edges. If an edit leaves an opening
   without room (a head course that no longer exists, no log left above
   it, too close to a corner) the wall set's `Warnings` say so.
4. **Add or move openings.** Select a wall and press *Opening*, then set
   `Kind`, `Anchor`, `Offset`, `Width`, and either `SillCourse` /
   `HeadCourse` (recommended) or `SillHeight` / `Height`. `SlotWidth`,
   `SlotDepth` and `BuckThickness` add the jamb slot and the buck.
5. **Get the timber out.** *Log list* writes a spreadsheet (and a CSV
   beside a saved document) with every log, purlin, joist, board and buck,
   their lengths, joints and volumes; *Export BTLx* writes the processings
   a CNC joinery line can read for the parts that map onto BTLx
   (square laps, roof cuts, housings, jamb slots), listing the rest.

![Knut house from the front left](docs/images/knut_house_front.png)

## What it does today

* **Knut house** command (or `features.make_knut_house(length, width,
  log_count, diameter, course_height, pitch, interior_wall)`): a complete small cabin
  from a handful of parameters, as a demo and a starting point. Nordic
  knut corners, a hewn trapezoid sill, a door standing on the second log
  (the threshold log; Sjömar 1988 p. 82: "Normalt brukar tröskelstocken
  vara den andra, tredje eller fjärde stocken"), a window beside the door
  (or in the back wall when there is no room for ILBA's clearance) and
  one in a gable, all with jamb slots, bucks and 3 % settling space, sill
  and head on log edges; log gables on the short walls with seam purlins
  and reistro boards with ridge boards, dovetailed floor joists across the
  short span with floor boards on them, ceiling beams under the top log
  with ceiling boards, corner stones; optionally an interior wall parallel
  to the gables, rising into the roof as a gable, with a door. Everything
  stays an ordinary wall set to edit, and the openings are tied to corners
  and courses, so they follow edits. Its only warning is the KNL-002
  groove note every Nordic house with ILBA's groove rule gets.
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
* **Log profiles** (`Profile`, group *Profile*), swappable on an existing
  house; walls, notches and grooves follow the profile:
  * *Round* (default).
  * *D-log*: round outside, sawn flat inside. `ProfileWidth` runs from the
    round outside to the flat face. The inside is taken from the plan's
    orientation for closed plans and from `InsideLeft` for open ones.
    Interior walls have an inside face on both sides, so by default
    (`InteriorSection` *Flat both sides*) they are sawn flat on both faces
    to the same wall thickness, `ProfileWidth` centred on the axis (a
    *round on two sides* section). *Same as outer walls* keeps the D-log
    section with its flat face on one side (files saved before this option
    get that, so their geometry does not change). K3-Cottage has no D-log
    profile and no interior wall type; its walls take their material and
    profile one by one (User Guide 10.2, 15), which is what this is.
  * *Round on two sides*: flat inside and outside faces `ProfileWidth`
    apart, round top and bottom (K3-Cottage's "Swedish Cope square log",
    Björk's *bilat timmer*). The groove is still scribed to the round top
    of the log below.
  * *Square / hewn*: `ProfileWidth` x `ProfileHeight` (0 = the course
    height, so courses sit flat on flat, as in K3-Cottage's square log
    where course height equals profile height). No lateral groove. `Wane`
    keeps the round corners of a log of `Diameter` where hewn faces do not
    reach them. A profile height below the course height leaves a chinking
    gap (warned).
  * Every profile is one shape: the log's circle clipped by a box
    (`layout.Section`), so the notch rule and the zero-interference proof
    are unchanged. Notch types valid per profile (others fall back to the
    by-shape saddle rule with a warning): see the table below.
* **Corner notches** (`NotchType`):
  * *Saddle (round notch)* cuts a cup in the underside of each upper log,
    scribed exactly to the crossing log below, whose top stays round. A
    downward cup cannot hold water. `NotchTopDepth` (K3-Cottage's `hUp`,
    default 0) moves part of the notch onto the top of the lower log; the
    planner warns that such a cup is not self-draining (ILBA 3.A).
  * *Nordic knut (rundknut)*: the Swedish/Norwegian double-notched corner
    (knut, laft). Every log is shaped to a hexagonal neck where it passes
    the corner, and gets an upper hak on its top and a lower hak on its
    underside; the haks of two crossing logs meet midway between their
    axes. `NeckWidthFactor` sets the neck's middle width (see the table
    below).
  * *Enkelhaksknut (tröskel + inhak)*: Björk's single-lock knut (also
    called enkelkatt, Siljansknut, Dalaknut), the Nordic knut with a step
    in each overhak floor: a threshold (*tröskel*) on the outer side and a
    deeper *inhak* on the inner side that takes a tooth of the upper log.
    The step lies a quarter of the neck's middle width from the knut centre
    (Björk: the inhak ends "1/4 av bredden -5mm från centrum", the tooth's
    side "1/4 av bredden +5mm"; with `NotchGap` 10 the model reproduces
    those 10 mm). `InhakDepth` (0 = H/8). Same profiles as the Nordic knut.
    Also cut at T-junctions: where the interior log is the upper one the
    tröskel faces its projecting head (outside the host wall), as at a
    corner; where the host log is upper there is no outer side, so the
    tröskel is put towards the host log's end (a modelling choice).
  * *Dovetail (full)* and *Half dovetail* (square, hewn and two-sided
    logs): log ends stop flush with the crossing wall's outer face (no
    projection), and each crossing meets on one sloped plane. Full: the
    plane falls both towards the lower log's outer face and towards the
    upper log's end, so every tail has compound slopes on top and
    underside. Half: it falls only towards the lower log's outer face, so
    tops slope across the log and undersides along it (Stonehouse: "the
    half dovetail notch has only a single angle running across the width of
    the tail on the upper side and along the length of the underside").
    Water runs out of the joint, and each log is locked against being
    pulled out along its axis. `DovetailSlope` (default 15 degrees, about
    Stonehouse's "notch drop"; Gott uses 1:3). Corners from 30 to 150
    degrees: on a skewed corner the footprint and the plane follow both
    log directions; log ends stay square, so one end corner stands proud
    of the crossing wall face (warned; a builder would cut the end parallel
    to that face). A slope too steep for the crossing overlap warns.
    At a T-junction with `TeeJoint` *Blind* the interior logs get a
    **dovetailed blind notch** (ILBA 3.C commentary: a dovetail or half
    dovetail is the first recommended way to make a blind notch resist
    separation): a half dovetail on the interior log's end, which stops at
    the host axis. Where the interior log lies on the host, the meeting
    plane falls towards the interior log's end, so its tail widens towards
    the end and cannot be pulled out; where the host lies on it the plane is
    flat. The host is housed over exactly the interior log's width, so no
    hidden pocket is left. A *Through* tee cannot be dovetailed and falls
    back to by-shape with a warning.

![Skewed full dovetail (63.4 degree corner), column pulled apart](docs/images/knut_skewdove_exploded.png)

![Dovetailed blind notch at a T-junction: host (pink) and interior (orange) logs pulled apart](docs/images/knut_blinddove_column.png)
  * *None* leaves the logs overlapping as in step 1.
* **Notch gap** (`NotchGap`, default 0 = scribed tight): a vertical gap left
  in every corner joint. For the Nordic knut and a saddle with `hUp` it is
  split around the meeting level (Björk leaves about 10 mm there for
  caulking; set 10 to match his drawings). For a plain saddle it opens the
  crown of the cup by the gap and runs out on the flanks, so the cup still
  bears on its scribed edges (ILBA 3.B.3 asks for a compression gap at the
  top of the notch). Off by default: no source found gives a size that
  belongs in a design model rather than in the shop, and the contact
  checks assume tight joints.
* **Lateral groove** (`LongGroove`): each log is grooved along its underside
  to the shape of the log below, so courses sit exactly `CourseHeight`
  apart. For equal round logs the groove is `D - H` deep and
  `sqrt(D^2 - H^2)` wide.
* **Openings** (command *Opening*, or `features.make_opening(ws, wall,
  offset, width, sill, height, kind, slot_width, slot_depth)`): doors,
  windows and plain openings, one document object each, listed in the wall
  set's `Openings`. `Anchor` says what `Offset` is measured from: the
  wall's start corner (to the near jamb, the default and the behaviour of
  older files), its end corner (back to the far jamb) or the wall centre
  (to the opening's centre, negative towards the start), so the opening
  keeps its place when the wall gets longer or shorter. `SillHeight` runs
  from the base plane; `SillCourse` / `HeadCourse` (>= 0) instead start the
  opening at the underside of one course and saw the logs up to the top of
  another, so sills and heads stay on log edges when the course height or
  log count changes (the frame is then the cut height minus the settling
  space). Course numbers that no longer exist are clamped to the top
  course and reported, as is an opening with no whole log left above it.
  The opening is sawn through
  every log in its height range; logs end either side of it, each piece a
  separate solid. A log the opening would leave thinner than 40 mm is cut
  through instead (K3-Cottage's "minimum residue of sawcut") with a
  warning: put sills and heads on course lines. `SlotWidth` /
  `SlotDepth` cut a vertical slot into every log end at both jambs for a
  spline or jamb post the logs can settle along (ILBA 5.D: "Both sides of
  each opening shall be keyed vertically"; Gott: "spline notches ... 1-1/2
  inches wide and 4 inches deep"; Norwegian *beitski*, Swedish *gåt*; K3's
  "mounting bar" in a "Notch" at a straight log end). `Height` is the
  frame height; the logs are sawn to `Height` + `SettlingSpace` (ILBA 5.A:
  "Settling space shall be provided for all doors and windows"). With
  `AutoSettling` the space is the wall set's `SettlingAllowance` (percent,
  default 3) of `Height`, and any opening with less is reported. 3 % fits
  logs dried to about 20 % (Treteknisk *Fokus på tre* 44: "ved ca. 20 %
  trefuktighet vanlig å regne 2,5 cm - 3 cm synk per meter"; KNL-002
  Table 1 works with 3 % settling); ILBA 5.A gives 6 % (3/4 in per foot)
  for green logs. `BuckThickness` > 0 adds a buck at each jamb as a
  separate solid (a `LogBucks` object; *Sync walls* creates or removes it
  after the property is changed): a flange lining the jamb across the
  wall, plus a comb filling the jamb slot, i.e. a T-shaped *T-beitski*
  (KNL-002 7.3: comb at least 1/4 of the wall thickness and 45 x 45 mm).
  The bucks stop at the frame height, so the settling space above them
  stays open (KNL-002 7.3: "Beitski må monteres med tilstrekkelig
  synkemonn"); they sit in wood the logs gave up, so they touch the logs
  but cannot overlap them. Openings work in interior walls (by wall index)
  as in outer walls. Grooves and corner notches are
  cut along whole logs first, as in the shop, so the header over a door
  keeps its groove. Warns when an opening is closer than ILBA 5.F's
  25.4 cm + D/2 to an intersecting wall's centreline.
![Door in an interior wall: bucks in the jamb slots, settling space above](docs/images/knut_bucks_door.png)

* **Interior walls and T-junctions** (`InteriorWalls`: pairs of points,
  start and end): an end on another wall's axis makes a T-junction. The
  interior wall starts half a course off the wall it meets, so their logs
  cross and the current `NotchType` cuts the joint (a dovetail only with
  *Blind*, see above). `TeeJoint` *Through*: the interior logs run through and
  project outside like a corner (the Nordic way, with knut heads on the
  outer wall). *Blind*: they stop at the other wall's axis, a blind notch
  (ILBA 3.C: "one log does not cross over or beyond the other"; K3-Cottage's
  "blind saddle notch"). Interior walls may end on other interior walls.
  After adding one, run *Sync walls with plan* (no objects are created
  during recompute).
* **Gable ends and purlins** (group *Roof*): `GableWalls` lists the outer
  walls that carry a log gable (for the default rectangle `[1, 3]`, the
  short walls); their neighbours become the eaves walls. Two roof planes
  rise at `RoofPitch` from the top of each eaves wall's top log, on its
  axis. The default 27 degrees is the Norwegian *fjordungsraust* (gable
  height a quarter of the house width, atan(1/2) = 26.6 degrees), "omkring
  27°" over most of Østlandet and Trøndelag (no.wikipedia *Torvtak*);
  Sjömar 1988 found about 30 degrees in most surveyed Swedish buildings,
  sod roofs flatter (22 to 27) and wood-covered roofs steeper. The roof
  surface reaches `EavesOverhang` past the eaves wall faces (default 450:
  Sjömar's "taksprånget 40-50 cm"); `GableOverhang` (500) is chosen, no
  source gives it. The gable walls continue above the eaves, course by
  course with their own parity, until less than 40 mm would be left under
  the ridge (K3-Cottage's rule for walls trimmed by a roof slope: "a log is
  not created, if the height of its residue in the wall is less than the
  Minimum residue of sawcut"). Every gable log is cut along both roof
  planes, so the logs shorten towards the ridge and their ends follow the
  slope. Purlins (Swedish *åsar*, Norwegian *åser*): round logs of
  `PurlinDiameter` (default 220 mm: Sjömar 1988 gives 22 to 23 cm top
  diameter for a 7 to 8 m span) whose tops touch the roof planes, plus a
  ridge purlin (*mönsås*, `RidgePurlin`) at the apex. Side purlins sit in
  the seams between gable courses, one every `PurlinCourses` courses
  counted down from the ridge (default 2: "som oftest ... over annenhver
  stokk", no.wikipedia *Åstak* after Karlsen; Andersson 2016: "åsarna
  timras in mellan gavelstockarna"); `PurlinCourses` 0 spaces `PurlinCount`
  purlins per side evenly instead. They run from gable to gable and
  project `GableOverhang` past the gable faces, warning when the clear span
  exceeds 7 m (Andersson 2016: a support every 5 to 7 m).
* **Purlin joint** (`PurlinJoint`): *Squared neck* (default) follows
  Sjömar 1988, Fig. 98 C/D: where the purlin passes through the gable it is
  hewn to a rectangular neck (`PurlinNeckWidth` x `PurlinNeckHeight`, 0 =
  0.5 x 0.6 of the purlin diameter, read off the drawing by eye since it is
  not dimensioned), and the gable has a matching rectangular cut-out that
  spans the course seam: the gable log below is cut on its top, the one
  above on its underside. Outside the gable the full round purlin runs on
  as the verge overhang (*gavelsprång*). *Whole purlin* scribes the gable
  logs around the whole round purlin (the behaviour before; files saved
  before this option keep it, and their evenly spaced purlins).
  Purlins are never cut, except by their own neck; the gable logs lose the
  shaped purlin by the same rule as every notch, so the two cannot
  intersect. The top log of each eaves wall serves as the eaves purlin
  (KNL-002: *raftestokk*, "Øverste stokk på langveggen").
* **Roof deck** (`RoofDeck`, separate solids in the roof object):
  * *Boards on purlins (reistro)*: the åstak deck, boards from the eaves
    to the ridge lying on the purlins ("På åstak ble det lagt reistro fra
    mønet til raften", no.wikipedia *Torvtak*), `BoardThickness` (35 mm:
    "helst over 1½" (3,5 cm)" under a sod roof) by `BoardWidth`, side by
    side over the whole roof length. Where the eaves log stands proud of
    the roof plane it loses that wood to the boards (Sjömar Fig. 100 B:
    "Trovirket infällt i väggbandet"), which is the only shaping of the
    eaves log the sources describe; no source says it is hewn to the slope
    as a whole.
  * *Rafters on purlins (ås-sparrtak)*: rafters `RafterWidth` x
    `RafterHeight` at most `RafterSpacing` apart between the gables' inner
    faces, from the eaves overhang to the ridge. Their tops are flush with
    the gable top and the purlins sit one rafter depth lower (Andersson
    2016 p. 128: "Sparrarnas överkant är placerade jäms med röstlivet ...
    Åsarna ligger därför sparr-tjockleken under röstlivet"), so the roof
    planes rise one rafter depth above the eaves logs. Each rafter is
    notched into the eaves log ("hakade ... i ett urtag i väggbandet").
  * Rafter and board sizes other than the board thickness are chosen, not
    sourced.
* **Floor and ceiling** (group *Floor*): `BeamWalls` names two parallel
  walls; `FloorJoists` puts floor joists (*golvbjälkar*) across between
  them, `JoistWidth` x `JoistHeight`, at most `JoistSpacing` apart
  (Riksantikvaren: formerly 0.8 to 1.0 m), centred on the seam above
  course `JoistCourse` of the first bearing wall (0: between the sill and
  course 1; Andersson 2016 p. 79: "Fem golvåsar är intimrade mellan varv 1
  och 2"). `JoistEnds` *Through* ends them flush with the bearing walls'
  outer faces, visible outside (Andersson p. 70), *Housed* stops them at
  the wall axis. `CeilingBeams` adds a beam course (*bjälklag*) the same
  way, `CeilingCourse` seams below the top of the bearing wall (1: under
  the top log; Sjömar p. 157: tie beams laid in "under väggbandet"). The
  wall logs they pass are cut around them; joists and beams stay whole
  (a `LogMembers` object). `JoistJoint` *Dovetail (laxstjärt)* lets each
  joist end into the bearing logs from above as a dovetail in plan: one
  inch (`JoistTailTaper` 25.4) narrower on each side at the neck, full
  width at the end (Jonsson 2021, Figs. 30 to 34: "En tum in markeras på
  var sin sida", then drawn "ut till noll"), so the wall cannot spread
  off the joist. Jonsson takes the tail length from the width of his
  measuring stick; `JoistTailLength` 0 uses half the bearing log's width
  (chosen). Joist and beam sizes are chosen.
* **Foundation** (`Foundation`): *Corner stones* under every corner and
  T-junction (Sjömar p. 86: houses carried on stones under the corner
  chains), or a *Foundation wall* under every wall, `FoundationHeight`
  high (300: Fokus på tre 44 wants the sill at least 0.3 m above ground),
  its outer face `FoundationSetback` inside the sill's (30 mm: "ca. 30 mm
  utenfor grunnmuren"). The sill sits on it; under whole sills at two
  heights (below) each wall's foundation stops under its own sill.
* **Chamfered purlin neck** (`PurlinJoint` *Chamfered neck, round gable
  logs*): Sjömar Fig. 98 B, "Åsens infästning med dubbla skåror i
  rundtimmer": in round gable logs the purlin is hewn to sloping flats
  (*fasning*) top and bottom where it passes the gable and sits in
  notches in the gable logs above and below. Modelled as a hexagonal neck
  (`PurlinNeckWidth` 0 = 0.64 Dp at the axis, `PurlinNeckHeight` 0 =
  0.8 Dp, the flats ending on the purlin's circle, 0.6 Dp wide; chosen
  like the Nordic knut neck, Fig. 98 B is undimensioned); the gable logs
  lose the shaped purlin, which gives the double notches. The squared
  neck (Fig. 98 C) is the one Sjömar draws for hewn timber.
* **Interior gables** (`InteriorGables`): interior walls parallel to the
  gables rise into the roof course by course and are cut to the roof
  planes like the gables, and the purlins pass through them with the same
  joint (Sjömar p. 152: side purlins carry the roof "över till gavlar och
  tvärväggar"; Fig. 98 caption: a purlin on the gables and a cross wall,
  a continuous beam on three supports). Under rafters they stop at the
  rafters' undersides, so the rafters rest on them.
* **Boards on the rafters** (`RafterBoards`, with *Rafters on purlins*):
  square sawn roof boards `BoardThickness` x `BoardWidth` on top of the
  rafters, running along the ridge (Sjömar p. 161: "I ås-sparrtak, där
  tron ligger i husets längdriktning"), from the eaves overhang to the
  ridge over the roof's length; the top board on each side is trimmed to
  the ridge. They are in the log list (`T<n>`) and the BTLx export (plain
  parts).
* **Sill** (*syll*, group *Sill*): `SillType` *Thicker round log* or
  *Hewn trapezoid* makes course 0 of every wall a sill. Sjömar 1988 p. 82:
  "När den ursprungliga syllen finns kvar är den grövre än övrigt
  väggtimmer och ofta trapetshuggen" (Fig. 42); his glossary has *stånda*,
  "Planhugga syllens undersida" (hew the sill's underside flat). The hewn
  sill has a flat underside `SillBottomWidth` wide, sides leaning in to
  `SillTopWidth` at the section top (`SillHeight`) and the round top of a
  `SillDiameter` log. Every course above rises by the sill's extra height,
  so course 1 meets the sill's top as it would an ordinary log and the
  crossing walls stay half a course apart; the notch rule, grooves and
  corner joints (saddle, Nordic knut, enkelhak) work unchanged. With
  dovetails (flush corners) the sill stays an ordinary log, with a
  warning. The ILBA projection follows the wider sill. `HalfSill` (on):
  the half-start walls begin with a *halvsyll* on a level base (Sjömar
  p. 82: "Idag grundlägger man oftast på jämnhöga grundmurar. Då timrar
  man in halvsyllar i tvärväggarna", Fig. 42 F; Andersson 2016 Fig. 4.3,
  4.4). Off: whole sills everywhere, the half-start walls' sills half a
  course lower (Sjömar Fig. 42 E, "Syllvarv med undersidan i olika höjd";
  Andersson Fig. 4.2). No source gives sill dimensions: the defaults
  (1.2 D round, 1.4 D hewn with height 0.8, bottom 0.75 and top 0.5 of
  the sill diameter) were read off Sjömar Fig. 42 by eye.

![Gable house: gable logs cut to a 27 degree roof, two side purlins and a ridge purlin](docs/images/knut_gable_iso.png)

![Gable end, square on: logs follow the roof planes, purlins through the gable](docs/images/knut_gable_end.png)

![Gable from inside, eaves wall hidden: gable logs notched around the purlins](docs/images/knut_gable_inside.png)

![Purlin through the gable, pulled apart: squared neck, rectangular cut-out across the course seam (Sjömar Fig. 98 C)](docs/images/knut_neck_apart.png)

![Purlin necks from outside: the round purlin runs on past the gable face](docs/images/knut_neck_outside.png)

![Reistro: roof boards from eaves to ridge on the purlins](docs/images/knut_reistro_iso.png)

![Reistro, section at the eaves: the boards let into the eaves log](docs/images/knut_reistro_section.png)

![Ås-sparrtak: rafters on purlins one rafter depth below the gable top, section across the house](docs/images/knut_rafters_section_all.png)

![Ås-sparrtak from inside](docs/images/knut_rafters_inside.png)

![Floor joists in the sill seam, ceiling beams under the top log, foundation wall (wall 0 hidden)](docs/images/knut_floor_cutaway.png)

![Section through a joist at the bearing wall: through to the outer face, foundation set back 30 mm](docs/images/knut_floor_joint.png)

![D-log house: interior wall sawn flat on both sides](docs/images/knut_dloginterior_section.png)

![Chamfered purlin neck in round gable logs, pulled apart (Sjömar Fig. 98 B)](docs/images/knut_chamfer_apart.png)

![Rafters with boards on top running along the ridge, an interior gable under them](docs/images/knut_interiorgable_iso.png)

![Interior wall rising into the roof as a gable, stopped under the rafters, purlins through it (eaves wall and deck hidden)](docs/images/knut_interiorgable_inside.png)

![Hewn trapezoid sills at a corner: whole sill and half sill on a foundation wall, dovetailed joist ends](docs/images/knut_sill_corner.png)

![Section through the long wall: hewn sill on the foundation wall](docs/images/knut_sill_section.png)

![Dovetailed joist ends let into the sill from above (cut at the sill seam)](docs/images/knut_sill_dovetail.png)

* **Log list** (command *Log list* with a wall set or wall selected, or
  `features.log_list(ws)` / `make_log_list_sheet(ws)` /
  `write_log_list_csv(ws, path)`): one row per log and purlin with a mark
  (`W<wall>-<course>`, `P<n>`), wall, course, kind (log, half log, sill,
  half sill, gable log, purlin), profile, diameter, width, height, axis length (projections
  included), stock length (measured on the finished pieces, so gable logs
  come out shorter), the joint at each end (notch type, T-junction, free
  end), the groove (scribed, flat, none), notches along the log (T-junction
  hosts, purlins), openings sawn through it, pieces, raw volume (section x
  axis length) and net volume (the finished solids). Then one row per
  sawn member: floor joists `J<n>`, ceiling beams `B<n>`, rafters `R<n>`,
  roof boards `T<n>` and opening bucks `K<n>` with their size (`sawn W x
  H`), length (rafters and boards along the slope), end joint (through,
  housed, dovetail, on the purlins, in the jamb slot) and exact volume;
  members are never cut, so stock = length and net = raw. Foundation
  blocks are masonry and left out. Below the rows: count, total length
  and volume per log diameter, then per member kind and section. The
  command fills a
  Spreadsheet (refreshed in place on the next run) and, when the document
  is saved, writes `<document>_<wall set>_loglist.csv` next to it.
* **BTLx export** (command *Export BTLx* on a saved document, or
  `features.export_btlx(ws, path)`): a BTLx 2.3.1 file (design2machine's
  XML exchange format for timber CNC machining) with one part per log
  piece, purlin and sawn member (joist, ceiling beam, rafter, roof board,
  buck), each with its stock box and placement. Processings are written
  only where they rebuild the model exactly: *JackRafterCut* for the roof
  cuts of gable logs and the plumb cuts of rafters and boards, *Lap* for
  box-shaped removals square to the part (corner laps of square logs cut
  by shape, the rectangular cut-outs squared purlin necks leave in the
  gable, the purlin necks themselves as four laps, joist and beam
  housings, window sill and head laps, jamb slots). A door through a log
  splits it into pieces, one part each. Everything else is listed per
  part in a `NotExported` user attribute: round, D-log, two-sided, waney
  and hewn sill sections (the part is the bounding box; BTLx has no
  processing for a log's round profile), scribed grooves, saddle cups,
  Nordic knut necks and haks, dovetails, dovetailed joists, rafter and
  board notches in the eaves log, the scribed (whole) purlin joint. BTLx's
  log-house processings (LogHouseHalfLap, LogHouseJoint, LogHouseFront,
  manual pp. 35 to 45) describe box laps on a square stock as well; their
  sign conventions are not verified by any reader here, so the plain Lap
  covers those cases. Every processing is checked by a reader that
  rebuilds its region from the parameters (ported from the FreeCAD
  Mortise workbench, which ported compas_timber's), and the test suite
  compares those regions with the OCCT solids; the files validate against
  the published schema. Not tried on a machine or in a BTLx viewer.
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

![Full dovetail corner on square logs](docs/images/knut_dovetail_corner.png)

![Full dovetail: corner column pulled apart](docs/images/knut_dovetail_exploded.png)

![Half dovetail: corner column pulled apart](docs/images/knut_halfdovetail_exploded.png)

![Door with jamb slots and a window](docs/images/knut_openings_iso.png)

![Door close-up: logs end at the jambs, header log above](docs/images/knut_openings_door.png)

![Interior walls: two T-junctions on the outer walls and one on an interior wall](docs/images/knut_tees_iso.png)

![T-junction, through: interior logs project outside](docs/images/knut_tees_junction.png)

![T-junction, blind: the outer face stays plain](docs/images/knut_teesblind_junction.png)

![Nordic knut corner](docs/images/knut_nordic_corner.png)

![Nordic knut: corner column pulled apart](docs/images/knut_nordic_exploded.png)

![Nordic knut: one log from above, upper hak and neck](docs/images/knut_nordic_log_above.png)

![Nordic knut: one log from below, lower hak](docs/images/knut_nordic_log_below.png)

![Nordic knut: section along wall 0 through the corner centre, crossing necks as hexagons](docs/images/knut_nordic_section_along_wall0.png)

### Nordic knut dimensions

Main source: A. Björk, *Timmerknuten: ett grundrecept* (2021), with its
worked example D 220 mm. "Stated" means a source gives the value; "chosen"
means the model picks it and the sources do not settle it.

| Quantity | Model | Source / status |
| --- | --- | --- |
| Neck section | Hexagon: 2 top, 2 middle, 2 bottom points | Stated: Björk p. 20, 32 to 33, Fig. 29/30, 48; KHM *Laftehals* (6-sided neck) |
| Top/bottom width of the neck | Groove width `sqrt(D^2 - H^2)`, points on the log circle at `+-H/2` | Stated: "the width of the hak on the top and underside ... also the same width as the long groove", points "always bound to the ring" (Björk p. 32 to 33). Björk's 90 mm for D 220 gives H 200.7 |
| Middle width of the neck | `NeckWidthFactor x D`, default 0.64 | Stated as 140 mm for D 220 (0.636), Björk Fig. 48; the factor scaling to other D is chosen |
| Neck length along the log | The crossing log's footprint (`D/2` each side at 90 degrees) | Chosen |
| Facets | Flat (axe-hewn chamfers, *överfasning* / *underfasning*) | Stated: Björk Fig. 4, 34 |
| Hak shape | Flat faces copying the crossing neck | Stated: the lower hak is "an exact copy" of the upper one, slope inverted (Björk p. 27) |
| Split between upper and lower hak | Midway between the two axes (`H/4` from each) | Björk's drawings stop the cuts at `U/2 - 5` and `U/2 + 5` with `U = H/2`; the model uses the middle and no gap. Plain dubbelhak split not stated in any source found |
| Sink | Crossing walls `H/2` apart, overlap `D - H/2` | Björk: "B1 should sink half the diameter" (p. 23); with his 90 mm groove the overlap is 120 mm, not 110: the statement is approximate |
| Long groove | Same as the other types, `sqrt(D^2 - H^2)` wide, equals the hak width | Stated (Björk p. 33). KNL-002 7.1: at least 45 % of D in outer walls, which conflicts with ILBA's 3/8 D maximum; the planner warns |
| Caulking space (*drevning*) | Not modelled (full contact) | Björk leaves about 10 mm (p. 22, Figs. 32/33, drawings) |
| Tröskel / inhak | *Enkelhaksknut* notch type: step at B/4 from the centre (B = middle width of the hexagon), tröskel outside, inhak inside, inhak depth H/8 | Stated: step position and the 10 mm gaps (drawings KBY612-02-01/02), tröskel best towards the outer edge ("fördel om tröskeln placeras mot ytterkant", p. 34). Chosen: inhak depth, read off section A-A of KBY612-02-01 (about U/4); not dimensioned in the text |
| Groove at the log end | Runs out to the end | Sv. Wikipedia "Timring": the moss groove should stop at the knut. Not modelled |
| Projection (*knutskalle*) | Same `ProjectionMode` as the other types | No length found in any Nordic source |

Compared with Björk's figures: the section along a wall through the corner
centre (above) shows the crossing log as a hexagon straddling the joint
between two logs of the wall and truncated top and bottom where the haks
meet, as in his Fig. 32; the single log shows the upper hak with sloped
walls, the flat floor and the chamfered neck of his Fig. 4, without the
tröskel and inhak of his single-lock variant (now the *Enkelhaksknut*
type, below).

![Enkelhaksknut: corner column pulled apart](docs/images/knut_enkelhak_exploded.png)

![Enkelhaksknut: one log from above, tröskel and inhak in the upper hak](docs/images/knut_enkelhak_log_above.png)

Not yet: Norwegian lock, notch relief (ILBA's concave notch profile),
taper, settling.

### Notch types per profile

| Profile | Saddle (by shape) | Nordic knut, enkelhaksknut | Dovetail, half dovetail | None |
| --- | --- | --- | --- | --- |
| Round | yes (round notch) | yes | refused: needs flat faces | yes |
| D-log | yes | yes, warns if the flat face cuts into the neck | refused: round outside | yes |
| Round on two sides | yes | yes, warns if the faces are narrower than the neck (Björk: the sides of a hewn log "cannot be narrower than the width of the hexagon's corners") | yes (Gott's Appalachian logs: "hewn only on the two faces, with the tops and bottoms left rounded") | yes |
| Square / hewn | yes: a boxed lap (K3-Cottage "notch by shape", "for walls and beams of any material") | refused: the neck is bound to the round top and bottom | yes | yes |

### How notching works

Every log first gives up its own shaping (the Nordic neck, its share of a
joint on its top); call the result its *shaped* solid. Every cut then
removes the shaped lower log of an overlapping pair from the upper log,
never the reverse. Each finished log is inside its own shaped solid and
outside every shaped lower log it overlaps, so no finished pair can
intersect, whatever the shaping is. One rule gives the corner cups, the
long grooves, `hUp` and both haks of the Nordic knut. Saddle tools are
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

* **Floor, ceiling and ridge boards**: `FloorBoards` and `CeilingBoards`
  lay boards (`FloorBoardThickness` 35, `FloorBoardWidth` 150, both
  chosen) on top of the floor joists and the ceiling beams, across them,
  between the walls' inner faces taken at each wall's widest log, so they
  never touch round logs (Andersson 2016 pp. 70 to 71, the reference
  floor: "golvbrädorna ... är spikade på golvåsarna").
  `SplitAtInteriorWalls` (on for new wall sets) lays joists, beams and
  boards out in each bay between interior walls that run parallel to them
  instead of sawing a slot through the interior wall. `RidgeBoards` puts
  one board per roof face along the whole roof on top of the deck, cut
  plumb where the two meet over the ridge (`RidgeBoardWidth` 150 and the
  `BoardThickness`, chosen; the sources read only show boards hung over
  the ridge to hold the cover, Andersson 2016 Figs. 6.8, 6.9). In the log
  list they are `F<n>`, `C<n>` and `N<n>`; BTLx exports the ridge boards
  with a plumb JackRafterCut.
* **Old files keep their geometry**: properties added later take the old
  behaviour when a file saved before them is opened (migration in
  `onDocumentRestored`), and `tests/fc_legacy_test.py` opens fixtures saved
  by older commits (`tests/data`), recomputes everything and compares each
  object with the shape the old code stored, solid for solid.

## Tests

```sh
python3 -m pytest tests          # layout core and notch planner, no FreeCAD needed
tests/run_freecad_tests.sh [--smoke]
                                 # Flatpak FreeCAD: all headless suites + xvfb screenshots
tests/run_appimage_tests.sh /path/to/squashfs-root/usr/bin [--gui | --gui-only | --smoke]
                                 # the same tests against an extracted FreeCAD AppImage
```

CI runs against the official FreeCAD 1.1.4 AppImage (cached, extracted, so
no FUSE). On every push and pull request, `.github/workflows/test.yml`
runs pytest and the smoke subset (`--smoke`: `fc_headless_test.py` and
`fc_smoke_test.py`, a saddle house and a gable house with zero
interference, contact and save/reopen checks), about 2 minutes;
Markdown/docs-only pushes skip it. The full suites and the screenshots
run in `.github/workflows/full.yml` nightly (skipped when `main` has not
changed since the last green full run) and on demand with
`gh workflow run full.yml`; it keeps the logs and screenshots as an
artifact for 7 days. BTLx files are validated against the BTLx 2.3.1
schema with lxml (`tests/validate_btlx.py`, also in pytest); the schema
is downloaded into `tests/out/btlx_schema/` (gitignored), not stored.

Old-file fixtures: `tests/fc_legacy_save.py`, run from a git worktree of
an older commit (instructions in its docstring), saves
`tests/data/legacy_<commit>.FCStd`; `tests/fc_legacy_test.py` checks that
the current code rebuilds every fixture's objects to the same solids.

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
* K3-Cottage User Guide v7.2, "Profile Catalog" (pp. 35 to 38): three
  profile types. Round log (Width = diameter, HRow "the key parameter",
  groove width DCut calculated); square log (Width, HRow, profile Height,
  Dcut = "width of the upper log face between chamfered corners", optional
  vertical notches); Swedish Cope square log (Width of the sawn faces, log
  diameter H, rounding height, HRow calculated). Its figure shows the
  square log stacked flat on flat (HRow = Height = 200) and the Swedish Cope
  log with flat vertical sides, round top and a cope on the underside.
  "Marking Notches" (p. 146): joint Type 1 "by shape: crossing logs are cut
  according to the shape of each other ... for walls and beams of any
  material".
* D. Stonehouse, *Getting to Know the Dovetail Notch*, BC Log School,
  Lesson 2.21 (2020):
  https://bclogschool.com/wp-content/uploads/2020/10/Lesson-2.21-Getting-to-Know-the-Dovetail-Notch.pdf
  Upper face "cut with a slope always running to the exterior face of the
  log (and the building)"; lower face "always cut with a slope running
  towards the end of the log"; the full dovetail has angled cuts "in both
  the length and width planes on both the upper and lower sides"; "Notch
  drop is approximately 15 degrees".
* P. Gott's Appalachian hewn log method, *Mother Earth News*,
  https://www.motherearthnews.com/diy/building-the-traditional-hewn-log-home-zmaz85jazgoe/ :
  "the top notch slopes downward from the inside to the outside face, while
  the bottom notch slopes up and in"; half dovetail pitch 1:3; logs "hewn
  only on the two faces, with the tops and bottoms left rounded"; 2 by 4
  splines in "spline notches ... 1-1/2 inches wide and 4 inches deep" at
  openings, so the logs can settle along them.
* ILBA glossary: "Dovetail Notch: Log ends cut into a fan appearance
  resembling a dove's spread tail"; "Half Dovetail Notch: Log end where one
  side only is sloped". ILBA 2000, 2.E.2 and 3.B.5 exempt dovetails from
  the extension and uncut rules.
* ILBA, *2000 Log Building Standards* (third party copy above): 3.C "A
  blind-notch shall resist the separation of the two log members it joins,
  or shall have mechanical fasteners" (commentary: "A blind notch is a log
  joint in which one log does not cross over or beyond the other log"; a
  dovetail or half dovetail on the blind notch is the first recommended
  method); 5.A "Settling space shall be provided for all doors and
  windows" (6 %, 3/4 in per foot of wall height, for green logs); 5.D
  "Both sides of each opening shall be keyed vertically"; 5.F openings at
  least 10 in plus half the log diameter from an intersecting wall's
  centreline.
* K3-Cottage User Guide v7.2, "Adding Openings" (pp. 111 to 117): shift
  from a wall reference point and threshold height; sawcuts when the
  opening is not a whole number of courses, "Minimum residue of sawcut"
  (a thinner remainder is cut through); straight log ends with a "Notch"
  for a mounting bar (report formula "Cubage of mounting bar = Notch area x
  Opening height"); "Maximal projection of blind saddle notch" for the
  T-joint, "when the end of the log related to one wall is inside the log
  of the other wall".
* Store norske leksikon, *beitski*: "et vertikalt, avstivet trestykke ...
  med tapp oppe og nede og glidespor langs siden, slik at tømmerveggen kan
  synke uten å henge seg opp". https://snl.no/beitski . KHM Nomina Rerum
  Mediaevalium, *Døråpning i laftehus*: Norwegian beitski, Swedish gåt /
  svärd, Finnish pieli.
* Store norske leksikon, *sinkelaft*: the log ends are joined with
  "sinking og kuttet i flukt med veggens ytterside" (flush, no projection).
  https://snl.no/sinkelaft . KHM Nomina Rerum Mediaevalium, *Laftehals*,
  entry 12: Norwegian "sink laft", Swedish "laxknut", Finnish
  "lohenpyrstö" (equivalent terms). No Nordic source found gives a slope.
* Björk 2021 (below), section 2.1.3 "Knuten i rundtimmer och timmer med
  bilade sidor": the neck dimensions are the same for round and hewn logs,
  and "det bilade timrets sidor inte kan vara smalare än bredden på
  sexkantens hörn".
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
* A. Björk 2021 (above), read in full for the Nordic knut: hexagonal neck
  rules (p. 20, 32 to 33, Fig. 48), parts of the knut (Fig. 4: överhak,
  överfasning, tröskel, inhak, underhak, underfasning, långdrag,
  mossränna, knutskalle), sink (p. 23), sections (Figs. 32/33), drawings
  KBY612-02-01/02 (cut depths `U/2 -+ 5`). PDF via the DSpace API:
  https://gupea.ub.gu.se/server/api/core/bitstreams/12249417-db97-4a40-bfa1-1c1e15973f68/content
* KNL-002, *Bransjenorm for laftebygg* (Norwegian log building industry
  norm), 7.1: groove (medfar) width at least 45 % of the smallest log
  diameter in outer walls.
  https://sag.no/wp-content/uploads/2023/10/bransjenormforlaftebyggkn-1.pdf
* K3-Cottage User Guide v7.2, 10.4 "Wall Trimming by Roof Slope" and
  10.5 "Creating a Log Gable Using Consoles and Openings" (pp. 93 to 99):
  walls trimmed to roof slopes, chamfered log ends, residue rules (log
  dropped under the minimum residue of sawcut, half log when the residue
  lies in one half of the course).
* Treteknisk, *Fokus på tre* 44: cross walls sit half a log height higher;
  under- and over-cuts lock the logs; settling 2.5 to 3 cm per metre.
  https://www.treteknisk.no/resources/6.-publikasjoner/1.-fokus-pa-tre/Fokus-nr-44.pdf
* Swedish Wikipedia, *Timring*: dubbelhak cuts top and underside; necks on
  both upper and lower sides give a hexagonal section; the moss groove
  should stop at the knut. https://sv.wikipedia.org/wiki/Timring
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

### Gables, purlins, deck, floor and sill (2026-11-29)

* P. Sjömar, *Byggnadsteknik och timmermanskonst*, doctoral thesis,
  Chalmers 1988, https://research.chalmers.se/publication/167344 : roof
  pitch "omkring 30 grader" in most surveyed buildings, set as a quarter
  or a third of the gable width (p. 66 to 67, Fig. 31); purlins "knutade
  in i gavelröstena" (p. 161) with a squared neck (*hals*, B x H2) in a
  cut-out spanning the seam, the round purlin running on as the
  *gavelsprång* (Fig. 98 C/D); purlin tops on one line parallel to the
  gable top; 22 to 23 cm top diameter for a 7 to 8 m span, 18 to 20 cm
  continuous over a cross wall (Fig. 98); eaves "taksprånget 40-50 cm"
  (p. 163); decking let into the eaves log (Fig. 100 B); tie beams under
  the top log (p. 157); purlins carried by the gables and cross walls
  (p. 152); boards along the house on rafter roofs (p. 161); the purlin
  in round gable logs with a chamfered neck and double notches (Fig. 98
  B); stones under the corners (p. 86); the sill thicker
  and often hewn to a trapezoid, half sills on level foundations, sills
  at different heights (p. 82, Fig. 42); *stånda* (glossary).
* G. Andersson (ed.), *Timmerbyggnader: Tematiska undersökningar av
  traditionella timringsmetoder*, Hantverkslaboratoriet, Göteborgs
  universitet 2016, https://gupea.ub.gu.se/handle/2077/41561 : purlins
  "timras in mellan gavelstockarna" (p. 124); purlins flush with the gable
  top ("jäms med röstlivet") under boards, one rafter depth below it
  under rafters (pp. 126 to 128); a purlin support every 5 to 7 m (p. 52);
  floor joists "intimrade mellan varv 1 och 2" with projecting heads
  (p. 79), or resting between two courses with visible ends (p. 70).
* no.wikipedia *Åstak* and *Torvtak* (citing Gunnarsjaa 2007 and Karlsen,
  *Lærebok i lafting* 1993): fjordungsraust about 27 degrees (gable height
  a quarter of the width) over most of Østlandet and Trøndelag, 22 to 27
  under sod roofs; purlins laftet into the gable, "som oftest ... over
  annenhver stokk"; reistro from ridge to eaves on åstak; boards preferably
  over 1.5 in (3.5 cm) under sod.
* G. Jonsson, *Traditionell timring: En studie kring en förindustriell
  verktygslåda*, BA thesis, Göteborgs universitet 2021,
  https://gupea.ub.gu.se/server/api/core/bitstreams/1ef6ed40-da68-4a9e-94b6-7dec7173e194/content :
  floor joists bound into the lower sills with a dovetail (*laxstjärt*),
  marked one inch in on each side and drawn out to nothing at the end,
  its length the width of a measuring stick (pp. 36 to 38, Figs. 30 to
  34; Fig. 50: sill course laid, joists let in).
* G. Andersson (ed.) 2016 (above), pp. 68 to 69, Figs. 4.2 to 4.4: the
  sill course may start on the long or the short walls, a whole sill one
  course lower on sloping ground, or an extra half log under the long or
  short walls on a level foundation.
* Riksantikvaren, *Know your house: Log buildings*: joist centre distance
  formerly 0.8 to 1.0 m.
* Treteknisk, *Fokus på tre* 44: sill at least 0.3 m above ground, its
  outer face about 30 mm outside the foundation wall.
* KNL-002: settlement of log gables changes the roof angle (Table 1);
  rafters must not push the *raftestokk* out as the house settles.
* K3-Cottage User Guide v7.2: profiles are round, square and Swedish Cope
  only (6.3); walls and beams take their material one by one (10.2, 11.2,
  15).
* Not found in any source: the purlin overhang past the gable, rafter
  spacing and sizes, joist and beam sizes, the course of a loft beam
  course, and the words *åsknut*, *åsände*, *åshode* (Sjömar calls the
  joint *knutskåra* with a *hals*, Andersson *åshak*). Those defaults are
  chosen and marked so in the property tooltips.

### BTLx (2026-11-29)

* design2machine, BTLx 2.3.1 schema
  https://www.design2machine.com/btlx/BTLx_2_3_1.xsd and manual
  `btlx_2_3_0.pdf` (part and reference side systems p. 5; JackRafterCut
  pp. 10 to 11; Lap pp. 31 to 34; LogHouseHalfLap, LogHouseJoint,
  LogHouseFront pp. 35 to 45, read for this export and not used).
* FreeCAD Mortise workbench (same author, LGPL-2.1-or-later),
  `freecad/mortise/btlx.py`: frames, the JackRafterCut and Lap readers and
  the lap fitting, ported; they in turn port compas_timber (Gramazio
  Kohler Research, MIT licence), `base.py` and `fabrication/jack_cut.py`,
  `lap.py`.

### Floors, ridge, roof forms and the Norwegian lock (2026-11-29)

* G. Andersson (ed.), *Timmerbyggnader*, Hantverkslaboratoriet 2016,
  pp. 70 to 71 (reference floor: boards nailed on the joists), Figs. 6.8
  and 6.9 (boards and cover hung over the ridge).
* P. Sjömar 1988 (above), Fig. 97: rafters joined at the ridge "med blad
  och dymlingar", no ridge board; p. 152 and the Fig. 98 caption: purlins
  carried by the gables and a cross wall (the Knut house's interior wall).
* Hipped (*valmat*) and lean-to (*pulpet*) roofs: searched, not built. No
  hits for valm or pulpet in Sjömar 1988 or Andersson 2016.
  no.wikipedia *Åstak* has one unreferenced sentence on hips ("med åspar i
  husets lengderetning vekselvis krysslagt med åspar i tverretningen") and
  says an åstak "kan også bære et ensidig pulttak". SINTEF Byggforsk
  523.291 *Laftede vegger* (2006) §315 advises against trusses where log
  walls run up into the gable; *Nybygging i seterlandskap* (Sør-Trøndelag
  2002) §2.9 allows lean-tos on annexes, pitch 1:5 or 1:4. DigitaltMuseum
  (Norsk skogmuseum, "Låve, stallåve") records a lafted annex with a
  pulttak. None shows how the log walls under a hip or a lean-to are
  formed (level walls with hip rafters, or log side walls trimmed to one
  slope), so building either would be invention.
* Norwegian lock (*nov med kam og kinninger*, Byggforsk 523.291 §441;
  *Fokus på tre* 44: "laft med kam, også kalt tapplaft"): dimensioned
  sources found this time, model not built yet. Gjør Det Selv, "Lær å
  lafte" (Dovre Handverk's method), https://gjoerdetselv.com/handverker-teknikker/lar-a-lafte :
  for a 15 cm log the kam (barke) is half the log width rounded up (8 cm),
  centred; the kinninger run out 6 cm past the outer wall line ("like
  langt ut i cm som stokken er bred i tommer"); barke height about half
  the notch height, on the upper log (notch height + 2 cm) / 2, cut
  5 to 10 mm low; bearing over 1/3 to 1/2 of the wall thickness. A
  Norwegian drawing series republished on
  https://ser-stroy.ru/norvejskaia-rybka-doma-i-bani-iz-lafeta/
  (Tegning 10 to 13, 22, 27, Figur 17; original book not identified): a
  7 x 7 cm square for the kam, kinninger ending 5 cm outside each face,
  their apex at half the course height. Byggforsk 523.291 §432: medfar at
  least 45 % on average, never under 35 % of the wall thickness. No
  source states the kinning flank angle; it follows from those points.
  Reconstruction (2026-11-29, not built yet; details in CLAUDE.md): each
  kinning facet is the plane through the face edge at W/2 + 5 cm (T12,
  T13), the face at mid height on the crossing centre line (T13) and the
  kam edge 3.5 cm from the centre line on top (T10, T12); Figur 17 / T22
  show the same section on the upper log; the barke is a slot across the
  lower log (T30, T34, GDS) and the upper log's tenon and kverk follow
  from the lower log's shape.

## License

LGPL-2.1-or-later, see `LICENSE`.
