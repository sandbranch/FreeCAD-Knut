#!/bin/bash
# Run the FreeCAD-side tests against an extracted FreeCAD AppImage, one at a
# time. Used by CI (.github/workflows/test.yml) and runnable locally:
#
#   tests/run_appimage_tests.sh /path/to/squashfs-root/usr/bin [--gui | --gui-only | --smoke]
#
# freecadcmd exits 0 even when a script raises, so every test writes its own
# log in tests/out/ and this script greps for the success marker.
# --gui also runs the screenshot tests, --gui-only runs just those; they
# need xvfb-run (Qt offscreen gives FreeCAD no OpenGL context).
# --smoke runs only the fast subset used on every push (headless basics and
# fc_smoke_test.py: one notch type and a basic roof); the rest runs nightly.
set -u
cd "$(dirname "$0")/.."
BIN=${1:?usage: run_appimage_tests.sh FREECAD_BIN_DIR [--gui | --gui-only | --smoke]}
GUI=${2:-}
status=0

run() {  # script marker
    rm -f "tests/out/$(basename "$1" .py).txt"
    timeout 1200 "$BIN/freecadcmd" "$1" > /dev/null 2>&1
    cat "tests/out/$(basename "$1" .py).txt" 2>/dev/null
    if ! grep -q "$2" "tests/out/$(basename "$1" .py).txt" 2>/dev/null; then
        echo "::error::$1 did not reach $2"
        status=1
    fi
}

run_gui() {  # script marker
    rm -f "tests/out/$(basename "$1" .py).txt"
    timeout 600 xvfb-run -a -s "-screen 0 1920x1200x24" env QT_QPA_PLATFORM=xcb \
        "$BIN/freecad" "$1" > /dev/null 2>&1
    cat "tests/out/$(basename "$1" .py).txt" 2>/dev/null
    if ! grep -q "$2" "tests/out/$(basename "$1" .py).txt" 2>/dev/null; then
        echo "::error::$1 did not reach $2"
        status=1
    fi
}

mkdir -p tests/out
if [ "$GUI" = "--smoke" ]; then
    run tests/fc_headless_test.py KNUT_HEADLESS_OK
    run tests/fc_smoke_test.py KNUT_SMOKE_OK
    exit $status
fi
if [ "$GUI" != "--gui-only" ]; then
    run tests/fc_headless_test.py KNUT_HEADLESS_OK
    run tests/fc_smoke_test.py KNUT_SMOKE_OK
    run tests/fc_notch_test.py KNUT_NOTCH_OK
    run tests/fc_joint_test.py KNUT_JOINT_OK
    run tests/fc_profile_test.py KNUT_PROFILE_OK
    run tests/fc_feature_test.py KNUT_FEATURE_OK
    run tests/fc_roof_test.py KNUT_ROOF_OK
    run tests/fc_step4_test.py KNUT_STEP4_OK
    run tests/fc_member_test.py KNUT_MEMBER_OK
    run tests/fc_sill_test.py KNUT_SILL_OK
    run tests/fc_btlx_test.py KNUT_BTLX_OK
    run tests/fc_roof2_test.py KNUT_ROOF2_OK
    run tests/fc_house_test.py KNUT_HOUSE_OK
    run tests/fc_legacy_test.py KNUT_LEGACY_OK
    # FreeCAD's Python has no lxml: validate the written files on the host.
    python3 tests/validate_btlx.py tests/out/knut_square.btlx tests/out/knut_round.btlx \
        tests/out/knut_sill.btlx | tee tests/out/btlx_validate.txt
    if ! grep -q BTLX_VALID tests/out/btlx_validate.txt; then
        echo "::error::BTLx files do not validate against the BTLx 2.3.1 schema"
        status=1
    fi
fi
if [ "$GUI" = "--gui" ] || [ "$GUI" = "--gui-only" ]; then
    run_gui tests/fc_gui_screenshot.py KNUT_GUI_OK
    run_gui tests/fc_gui_nordic.py KNUT_GUI_NORDIC_OK
    run_gui tests/fc_gui_cases.py KNUT_GUI_CASES_OK
fi
exit $status
