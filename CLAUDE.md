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
