# Apex for GP Bikes

Windows desktop telemetry and setup assistant · 3.0 Preview 2

[Download the Windows x64 preview](windows/Apex-GPBikes-3.0-preview2.exe) · [SHA-256](SHA256SUMS)

## Ride

1. In GP Bikes, enable the native proxy_udp64.dlo plugin with these proxy_udp.ini values. Restart the game after changing them.

   ```ini
   [params]
   enable = 1
   ip = 127.0.0.1:3001
   info = 1
   ```

2. Open Apex, start a run and check the live status. Only one receiver should use local UDP port 3001.
3. Finish the run to review setup suggestions, inspect track hotspots and compare trends. Save a session explicitly to reopen it later.

## Setup changes

Review the evidence before testing a suggestion. File export depends on verified bike-specific mappings. Other adjustments may require manual garage changes. Use a new versioned setup for each test. Keep the original for comparison.

## Development

Run from the project root using Python 3.11 with Tk installed.

```sh
python app.py
```

Run the synthetic checks without GP Bikes.

```sh
python testcorners.py
python test300.py
```

To package a fresh Windows executable with PyInstaller on Windows, run the following commands.

```powershell
py -m pip install pyinstaller
py -m PyInstaller --onefile --windowed --name Apex-GPBikes app.py
```

The bundled preview is an existing build. A local rebuild may differ.
