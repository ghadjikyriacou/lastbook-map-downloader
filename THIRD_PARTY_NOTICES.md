# Third-party notices – LastBook Map Downloader

LastBook Map Downloader is © 2026 GH IT Services and is released under the **MIT License** (see `LICENSE`).
It is an independent tool. It is **not made, approved or endorsed by Lastbook.**

This file lists what the program uses or builds on, and what that means for you. It is general information, not legal advice.
Where it says a licence was "taken from the project's own published licence", check the current text before a public release.

## 1. Map data – OpenStreetMap (ODbL 1.0)

- **What:** the maps and search names this program builds come from OpenStreetMap data.
- **Licence:** Open Database Licence (ODbL) 1.0 – <https://opendatacommons.org/licenses/odbl/1-0/>
- **Attribution to use:** **© OpenStreetMap contributors** – <https://www.openstreetmap.org/copyright>
- **Provided by:** Geofabrik GmbH, <https://download.geofabrik.de>. Geofabrik states that the data on its download server is under the ODbL.

### What the ODbL means for you

- You may use the data for any purpose, including commercial use, **if you credit OpenStreetMap** and follow the licence.
- **Using the program on your own computer** (downloading, building and installing maps for yourself or inside your organisation) needs no more than the attribution that Lastbook and this program already show.
- **Sharing or selling files built with this program** (for example `national.sqlite`, the region files in `derived/geo/regions/`, or the OpenStreetMap rows added to `places.sqlite`) is **redistribution of a derived database.** Then: keep the "© OpenStreetMap contributors" attribution; offer the derived database under the ODbL (share-alike); and do not use technical measures that stop others from using it under the ODbL.
- `places.sqlite` mixes OpenStreetMap rows with Lastbook's own data (from other sources). If you distribute that file, the combination needs care: take advice before doing so.
- Images or rendered maps made from the data are "produced works": they need attribution, but not share-alike.

## 2. Data service – Geofabrik

The program downloads the region list (`index-v1-nogeom.json`), checksum files and extracts from `download.geofabrik.de`. It identifies
itself as `LastBookMapDownloader/<version>` and makes one request at a time. Geofabrik is a free service run by a company: please be
considerate with it, and if many people in your organisation will use this program, consider hosting a mirror of the extracts you use.
This package is not affiliated with Geofabrik.

## 3. Lastbook (MIT License)

> MIT License – Copyright (c) 2026 Lastbook contributors

The lists of road classes, land-use classes and help-point classes in this program were adapted from Lastbook's `tools/build_map.py`, and the
program writes the file formats that Lastbook reads (`national.sqlite`, `places.sqlite`). Lastbook is licensed under the MIT License; its
copyright notice and licence terms are retained here as the MIT License requires:

```
Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files
(the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge,
publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH
THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
```

"Lastbook" is the name of a third-party product. It is used here only to say what this tool works with.

## 4. Software this program uses but does not include

| Software | Licence (upstream) | Note |
|---|---|---|
| Python and its standard library (including `sqlite3`, `tkinter`, `urllib`) | Python Software Foundation License | Not included. The installers help you install Python from your system's package manager, winget, Homebrew or python.org. |
| Tcl/Tk (behind `tkinter`) | Tcl/Tk License (BSD-style) | Not included. |
| SQLite | Public domain | Not included. Used through Python. |
| winget, Homebrew, apt, dnf and other package managers | Their own licences | Only run by the installers, with your permission. Nothing is redistributed. |

This program contains **no third-party source code** apart from the adapted class lists described in section 3. It needs no packages beyond
Python's standard library.

## 5. Country outlines – Natural Earth

The built-in fallback list of the 27 EU countries (used only when Geofabrik's list cannot be loaded) was prepared with bounding boxes computed
from Natural Earth country boundaries, which are in the **public domain** (<https://www.naturalearthdata.com/about/terms-of-use/>). No
Natural Earth data files are included; only a handful of numbers.
