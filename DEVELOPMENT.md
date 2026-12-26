# Development and verification

Run scripts from the repository root. These tests mix top-level assertions, main blocks and unittest. Discovery alone misses checks. The runner starts fresh interpreters to isolate mutable globals. It prints elapsed seconds and exits nonzero on failure.

- During edits, use e.g. python check.py test306.py. For related changes use the test map in AGENTS.md.
- python check.py core runs six display-free scripts. python check.py ui runs three display scripts. The latter need Tk and a working display, with ImageMagick import and writable /tmp for test302ui.py on Linux. Use an isolated desktop or xvfb-run -a python check.py all where available.
- python check.py all runs both sets. Retain optional real setup checks in test303.py and test304.py for authorized samples. Do not declare UI or game validation from core results.
- For a release, verify the full suite on the candidate source, build once with the known Windows packaging environment, record tool versions and command, and smoke-test that exact EXE on Windows. Check GP Bikes UDP, setup identity, new-file-only writes and session round-trip. Rebuild after relevant source or packaging changes. Verify SHA256SUMS against the final binaries before distribution. No reproducible packaging recipe was present on main at 18e15a0.

## One line per completed feature in the existing handoff

Revision / scope / elapsed minutes / tokens and peak context if exposed / agent count / test scopes and seconds / builds / retries and cause / outstanding checks. Use unknown for missing data. Compare medians after five similar features, including failures and reopened defects. Avoid storing logs or rider data.

## Baseline, Nov 26 to Dec 25 2026

Four reachable commits across main and v2.18, no PRs, GitHub Releases or Actions runs. Preview 2 to 6 changed 22 paths (+889/-163 lines, including tests and docs). The two Windows binaries total 24,463,509 bytes. Source-only fetches avoid that payload when binaries are irrelevant. Prior sessions reported CSV and counting fixes, but snapshots cannot distinguish rework from new functionality. Historical token, context, tool, agent, installation and build costs were unavailable.

At 18e15a0, importing test302 fixtures ran four 201-frame tire cases in four additional scripts. Guarding those assertions removes 3,216 repeated frame additions per full suite (1,608 core). All four still run in test302.py. Python 3.12.16 Linux, three interleaved runs per version with no concurrent suite, median core wall 2.632 to 2.564 s, child CPU 2.624 to 2.559 s. Ranges overlap. An earlier batch with overlapping work showed the opposite direction. Treat timing gains as unproven. All core scripts passed. No display was available.

Prioritize scoped iteration and reuse of verified results, then avoiding unnecessary packaging. A single testcorners.py run took 0.232 s versus about 2.6 s for core. This only saves time on intermediate checks. No evidence justifies a result cache, additional workers or new CI services.
