# The fc_*.py scripts run inside FreeCAD (see run_freecad_tests.sh); their
# names match pytest's *_test.py pattern, and importing them outside FreeCAD
# would overwrite their logs in tests/out/. Keep pytest to test_*.py.
collect_ignore_glob = ["fc_*.py"]
