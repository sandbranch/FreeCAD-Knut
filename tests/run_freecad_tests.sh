#!/bin/sh
# Run the FreeCAD-side tests against the Flatpak FreeCAD, one at a time,
# each capped at 2 GB of memory. Results land in tests/out/.
# --smoke stops after the fast subset CI runs on every push.
#
# The GUI test needs a real X server: Qt's offscreen platform in the Flatpak
# build has no OpenGL ("QOpenGLWidget is not supported on this platform") and
# saveImage() hangs, so it runs under xvfb-run instead.
set -u
cd "$(dirname "$0")/.."
CAP="systemd-run --user --scope -q -p MemoryMax=2G -p MemorySwapMax=0"
status=0

timeout 300 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_headless_test.py >/dev/null 2>&1
cat tests/out/fc_headless_test.txt
grep -q KNUT_HEADLESS_OK tests/out/fc_headless_test.txt || status=1

timeout 600 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_smoke_test.py >/dev/null 2>&1
cat tests/out/fc_smoke_test.txt
grep -q KNUT_SMOKE_OK tests/out/fc_smoke_test.txt || status=1
[ "${1:-}" = "--smoke" ] && exit $status

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_notch_test.py >/dev/null 2>&1
cat tests/out/fc_notch_test.txt
grep -q KNUT_NOTCH_OK tests/out/fc_notch_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_joint_test.py >/dev/null 2>&1
cat tests/out/fc_joint_test.txt
grep -q KNUT_JOINT_OK tests/out/fc_joint_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_profile_test.py >/dev/null 2>&1
cat tests/out/fc_profile_test.txt
grep -q KNUT_PROFILE_OK tests/out/fc_profile_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_feature_test.py >/dev/null 2>&1
cat tests/out/fc_feature_test.txt
grep -q KNUT_FEATURE_OK tests/out/fc_feature_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_roof_test.py >/dev/null 2>&1
cat tests/out/fc_roof_test.txt
grep -q KNUT_ROOF_OK tests/out/fc_roof_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_step4_test.py >/dev/null 2>&1
cat tests/out/fc_step4_test.txt
grep -q KNUT_STEP4_OK tests/out/fc_step4_test.txt || status=1

timeout 1200 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_member_test.py >/dev/null 2>&1
cat tests/out/fc_member_test.txt
grep -q KNUT_MEMBER_OK tests/out/fc_member_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_sill_test.py >/dev/null 2>&1
cat tests/out/fc_sill_test.txt
grep -q KNUT_SILL_OK tests/out/fc_sill_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_btlx_test.py >/dev/null 2>&1
cat tests/out/fc_btlx_test.txt
grep -q KNUT_BTLX_OK tests/out/fc_btlx_test.txt || status=1
# FreeCAD's Python has no lxml: validate the written files on the host.
python3 tests/validate_btlx.py tests/out/knut_square.btlx tests/out/knut_round.btlx \
    tests/out/knut_sill.btlx | tail -1 | grep -q BTLX_VALID || status=1

timeout 1200 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_roof2_test.py >/dev/null 2>&1
cat tests/out/fc_roof2_test.txt
grep -q KNUT_ROOF2_OK tests/out/fc_roof2_test.txt || status=1

timeout 1500 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_house_test.py >/dev/null 2>&1
cat tests/out/fc_house_test.txt
grep -q KNUT_HOUSE_OK tests/out/fc_house_test.txt || status=1

timeout 900 $CAP flatpak run --command=FreeCADCmd org.freecad.FreeCAD \
    tests/fc_legacy_test.py >/dev/null 2>&1
cat tests/out/fc_legacy_test.txt
grep -q KNUT_LEGACY_OK tests/out/fc_legacy_test.txt || status=1

timeout 300 xvfb-run -a -s "-screen 0 1920x1200x24" $CAP flatpak run \
    --socket=x11 --env=QT_QPA_PLATFORM=xcb org.freecad.FreeCAD tests/fc_gui_screenshot.py >/dev/null 2>&1
cat tests/out/fc_gui_screenshot.txt
grep -q KNUT_GUI_OK tests/out/fc_gui_screenshot.txt || status=1

timeout 300 xvfb-run -a -s "-screen 0 1920x1200x24" $CAP flatpak run \
    --socket=x11 --env=QT_QPA_PLATFORM=xcb org.freecad.FreeCAD tests/fc_gui_nordic.py >/dev/null 2>&1
cat tests/out/fc_gui_nordic.txt
grep -q KNUT_GUI_NORDIC_OK tests/out/fc_gui_nordic.txt || status=1

timeout 600 xvfb-run -a -s "-screen 0 1920x1200x24" $CAP flatpak run \
    --socket=x11 --env=QT_QPA_PLATFORM=xcb org.freecad.FreeCAD tests/fc_gui_cases.py >/dev/null 2>&1
cat tests/out/fc_gui_cases.txt
grep -q KNUT_GUI_CASES_OK tests/out/fc_gui_cases.txt || status=1

exit $status
