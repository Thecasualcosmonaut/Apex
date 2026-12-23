# Apex 3.0 Preview 6

In Tune, ride through a corner repeatedly using checkpoint resets. Finish, then choose Track → Time a corner. Pick two dots in riding order. Scroll to zoom. The dots represent directional gates roughly 110 m apart. Leave room on both sides of the corner. Cross both gates above 36 km/h with no interruption. Results are descriptive medians by reported setup name, tire targets, weather and road. Save changes under distinct names. The most recent 3,000 splits per ride are available. Only explicitly saved sessions retain them.

A/B needs three clean laps per side with matched sections and at least two laps with the original issue. Pace must clear the largest of 100 ms, 0.1% of slower median pace and 1.5 times the larger median absolute deviation. These are heuristic thresholds.

Fork dive and shock squat use separate rolling neutral references. The thresholds scale with reported nominal travel at 55/120 front and 20/60 rear. Missing or implausible values fall back to 55 and 20 mm. These are experimental settings. Balance shows reference coverage for sustained braking and drive phases.

Additional checks use python test_compare6.py, python test306.py and python test306ui.py (requires a display).

Based on Thecasualcosmonaut/Apex main 69e8d41. Run with Python 3.12 and Tk using python app.py. Enable GP Bikes proxy_udp.ini [params] enable = 1, info = 1 and ip = 127.0.0.1:3001. For a fresh Windows build run py -m PyInstaller --onefile --windowed --name Apex-GPBikes app.py with PyInstaller installed.

For offline compounds, open Tools → Load setup and select a BSB23 BMW .stp. Garage shows saved pressures and temperature targets without GP Bikes. Run python test304.py with a Tk display to check the offline views.

Run python test303.py, python test302.py and python testcorners.py for synthetic checks. The UI test test302ui.py needs a display and ImageMagick import on Linux.

Apex reads the saved BSB23 BMW tire indices at 152 and 156 in a matched setup. Unsaved garage changes are invisible to UDP. Confirm tire swaps by saving and reloading before a new run. When no file is matched, BSB BMW setup names with F-SC1 R-SC0 or SC1-SC0 tags supply tire targets. In Tools → Run settings select chart values or enter numeric overrides for the next run. Missing compounds have no assumed target. The profile chart is specific to the rider's BSB tire set.

Use Tune for checkpoints. Stage in first, hold throttle before release and reach at least 60 km/h. Repeated starts display 1–60 km/h, observed RPM grouped to 250, first gear slip and lift. Trends includes 1–100 km/h. Repeated resets separate ride summaries. Index, detailed map and setup recommendations apply to the current ride. A/B retains strict single-outing identity checks.
