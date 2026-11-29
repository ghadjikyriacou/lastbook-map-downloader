# LastBook Map Downloader

**OpenStreetMap maps for any region of the world, for an installed [Lastbook](https://lastbook.org).** Pick regions from a list, and the program downloads the data, builds the map, installs it in your Lastbook library, and makes the place names searchable in Lastbook. It checks every install, shows what is installed, and tells you when newer data exists.

<!-- After you create the repository, add the build badge:
[![CI](https://github.com/OWNER/REPO/actions/workflows/ci.yml/badge.svg)](https://github.com/OWNER/REPO/actions/workflows/ci.yml)
-->

![The LastBook Map Downloader window](docs/images/window.png)

> **Independent tool.** LastBook Map Downloader is made by GH IT Services. It is not made, approved or endorsed by Lastbook. It is provided "as is", without warranty; read the [licence](LICENSE) and the notes below.

## What it does

- **Every region Geofabrik offers**: continents, countries and sub-regions, from Geofabrik's live list, with checkboxes, search and a continent filter.
- **Builds the map** from OpenStreetMap: roads, railways, rivers, lakes, land use, place names, help points (hospitals, pharmacies, fuel…), islands, and the sea around all-island regions.
- **Installs it in your Lastbook library** and adds names (places, help points and, optionally, street names) to Lastbook's own search, also in Latin letters for Greek and Cyrillic names.
- **Checks everything**: download checksums, database integrity, exact counts after merging, a search test. If a check fails, your library is left as it was.
- **Keeps it current**: shows what is installed, compares checksums with Geofabrik, rebuilds what changed, removes regions, and restores the map you had before.
- **Creates a Lastbook library** if there is none, so you do not have to choose a US map in Lastbook's own setup.
- **Runs on Windows, macOS and Linux** with only Python's standard library. No packages to install.

## Support the project

If it is useful to you, there is a **♥ Donate** button in the window.
Or click on [![Revolut](https://img.shields.io/badge/Revolut-191C1F?logo=revolut&logoColor=fff)](https://revolut.me/ghadjikyriacou)

## Install

Clone this repository:

Download ZIP: https://github.com/ghadjikyriacou/lastbook-map-downloader/archive/refs/heads/main.zip

or
```
git clone https://github.com/ghadjikyriacou/lastbook-map-downloader.git
```

You need **Python 3.9 or later with tkinter** (the window). The installers check for it, install what is missing, and create a launcher:

| System | Run |
|---|---|
| Windows | double-click `install_windows.bat` |
| macOS | double-click `install_macos.command` (right-click → Open if macOS asks) |
| Linux | `./install_linux.sh` |

Then start **LastBook Map Downloader** from the launcher, or:

```
python3 lastbook_map_downloader.py          # on Windows: py lastbook_map_downloader.py
```

## Use

1. Close Lastbook.
2. Tick one or more regions (start with a small country) and press **Install / update selected**.
3. Open Lastbook: the map and the search now include the new regions.

Everything is also available without the window:

```
python3 lastbook_map_downloader.py list [words]
python3 lastbook_map_downloader.py install greece cyprus
python3 lastbook_map_downloader.py installed
python3 lastbook_map_downloader.py update
python3 lastbook_map_downloader.py remove cyprus
python3 lastbook_map_downloader.py restore
python3 lastbook_map_downloader.py create-library
python3 lastbook_map_downloader.py selftest [--offline]
```

The full **[user manual](USER_MANUAL.md)** explains every part of the window, the files that are changed, the checks, troubleshooting and the limits.

## Limits, said plainly

- **No terrain or relief**, and **no house-number address search** (street names are searchable).
- **Mainland coastlines** are not redrawn: islands and all-island regions (Cyprus, Malta, Iceland…) get an accurate coast, but the coast of a mainland country still comes from Lastbook's coarse world outline.
- Extracts are read by code in plain Python: small countries take minutes, large ones hours and many gigabytes of memory. Continents are not practical; the planet is out of reach.
- Tested on Linux, on small made-up extracts and a made-up catalogue, and against Lastbook's own map server. **Not yet run against a real country extract**, and the Windows and macOS installers have been checked only in simulation. Please report what you find.

## Development

No dependencies; one program file, `lastbook_map_downloader.py`.

```
python -m unittest discover -s tests -v           # engine, manual-in-sync and installer tests
xvfb-run -a python3 -m unittest discover -s tests # on Linux, to include the window test
python scripts/make_release.py                    # builds dist/LastBook-Map-Downloader-<version>.zip
```

See [CONTRIBUTING.md](CONTRIBUTING.md). Changes are listed in [CHANGELOG.md](CHANGELOG.md). Please report security problems as described in [SECURITY.md](SECURITY.md).

## Licence, data and attribution

- The program is released under the **[MIT License](LICENSE)**, © 2026 GH IT Services.
- Map data © **[OpenStreetMap contributors](https://www.openstreetmap.org/copyright)**, [Open Database Licence (ODbL)](https://opendatacommons.org/licenses/odbl/1-0/). Extracts by [Geofabrik](https://download.geofabrik.de). If you share maps built with this program, keep the attribution and read [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md) first.
- The program contacts only `download.geofabrik.de`, sends no information about you, and has no telemetry.
