# Apex development

- Python 3.12 with Tk. No package install needed for core checks. Run python check.py TESTFILE during iteration. Run python check.py core after shared logic changes and python check.py all before declaring a feature fully verified. A full run on the same revision covers core. Report missing checks explicitly.
- Map: test300.py timing/index, test302.py tires and launches, test303.py setup recognition, test306.py gates and suspension, test_compare6.py A/B, testcorners.py grouping. UI: test302ui.py launches, test304.py compounds, test306ui.py track. Register new display scripts in check.py.
- Preserve original .stp files, opt-in session saving and crash/grass filtering. Never use rider data as a default fixture. See DEVELOPMENT.md for release checks and handoff.
