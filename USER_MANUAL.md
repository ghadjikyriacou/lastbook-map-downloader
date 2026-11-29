# LastBook Map Downloader – User Manual

**Version 2.8 · GH IT Services**

---

## 1. What this program is

LastBook Map Downloader is a small desktop program that adds **OpenStreetMap maps of any region of the world** to an installed copy of **Lastbook**. You choose regions from a list (continents, countries and sub-regions), and the program downloads the data, builds a map from it, installs it in your Lastbook library, and makes the place names searchable in Lastbook.

In plain terms, it does four jobs:

1. **Downloads** OpenStreetMap extracts from Geofabrik (`download.geofabrik.de`), checking each file against Geofabrik's published checksum.
2. **Builds** a map: roads, rivers, lakes, land use, railways, place names, help points (hospitals, pharmacies, fuel stations and so on), islands and – for island regions – the surrounding sea.
3. **Installs** that map into your Lastbook library and adds the place names, help points and (optionally) street names to Lastbook's own search, so "Find a town, ZIP or place" finds them.
4. **Keeps it current**: it shows what is installed, checks whether Geofabrik has newer data, and rebuilds what has changed.

Every install is **checked** (see section 9). If a check fails, your library is left exactly as it was.

### What it does not do

Be clear about these before you start:

- **No terrain or relief** (hill shading, contours). Those need other data and other builders.
- **No address search** (house numbers). Street names can be searched; individual house numbers cannot.
- **The coastline of a mainland country is not redrawn.** Islands and all-island regions (Cyprus, Malta, Iceland and similar) get an accurate coast; the coast of a mainland country still comes from Lastbook's own coarse world outline (section 8).
- It does not replace Lastbook. It only adds map data and search names to a Lastbook library that already exists.

---

## 2. Requirements

| Requirement | Details |
|---|---|
| Lastbook | Installed. It needs a **library**: a folder that contains `library-data/catalog.json`. Lastbook's own setup creates one, but only by offering US state maps; if you do not want that, this program can create an empty library for you (section 4). |
| Python | **3.9 or later**, with **tkinter** (the window). Nothing else: the program uses only Python's standard library. |
| SQLite features | R-tree and FTS5. Normal Python installations have both. The self-test checks. |
| Internet | Access to `download.geofabrik.de`. Nothing else is contacted. |
| Disk space | At least **1 GB free** in the library and **0.5 GB** in the download cache, as a minimum check. Real needs depend on the region (section 11). |
| Memory | Small countries: a few hundred MB. Large countries and continents: many gigabytes (section 11). |

Close Lastbook while the program works. It replaces files that Lastbook reads.

---

## 3. Installation

The package contains one program file, `lastbook_map_downloader.py`, plus a **dependency installer** for each system. The installers check for Python, tkinter and SQLite, install what is missing, create a launcher, and offer to run the self-test.

### Windows

1. Double-click **`install_windows.bat`**.
2. It looks for Python 3.9+. If none is found it offers to install Python 3.12 with **winget** (for the current user, no administrator rights needed). If winget is not available it opens the python.org download page; when you install Python there, tick **"Add python.exe to PATH"** and keep **"tcl/tk and IDLE"** ticked.
3. It creates a **Desktop** and **Start Menu** shortcut named *LastBook Map Downloader*, and a launcher file next to the program.
4. If Python was just installed, Windows may need a new session to see it: close the window, open the installer again.

### Linux

1. Open a terminal in the program's folder and run `./install_linux.sh` (if needed: `chmod +x install_linux.sh`).
2. It supports **apt, dnf, yum, zypper, pacman and apk**. It asks before installing packages (`python3` and the tkinter package of your distribution) and uses `sudo` when you are not root.
3. It creates an **application-menu entry** and the command `lastbook-map-downloader` in `~/.local/bin`.
4. Options: `--yes` (no questions), `--dry-run` (show only), `--no-launcher`, `--self-test`.

### macOS

1. Double-click **`install_macos.command`** (if macOS refuses, right-click it, choose **Open**, and confirm; or run `chmod +x install_macos.command` in Terminal first).
2. It looks for a Python 3.9+ that has **Tk 8.6 or newer**. The Python that ships with macOS has an old Tk 8.5 and is deliberately not used. If none is found it offers `brew install python-tk@3.12` when Homebrew is present, or opens the python.org download page (the official macOS installer includes a suitable Tk).
3. It creates **`~/Applications/LastBook Map Downloader.app`**. Drag it to the Dock if you like.

### Starting the program without an installer

If Python 3.9+ with tkinter is already present you do not need an installer:

```
python3 lastbook_map_downloader.py
```

On Windows: `py lastbook_map_downloader.py`.

> **Honest note on testing.** The program and the Linux installer were tested on Linux. The Windows and macOS installers were checked in simulation (their logic and syntax), not on real Windows or macOS machines. If an installer fails, install Python 3.9+ with tkinter by hand and start the program directly.

---

## 4. First start

When the window opens it does these things by itself:

1. **Finds your Lastbook library.** It looks at the `LASTBOOK_DATA` environment variable and at Lastbook's settings file (`~/.config/Lastbook/settings.json` on Linux; `~/Library/Application Support/Lastbook/settings.json` on macOS; `%APPDATA%\Lastbook\settings.json` or `%LOCALAPPDATA%\Lastbook\settings.json` on Windows), and accepts a folder only if it contains `library-data/catalog.json`. If nothing is found, press **Browse…** and choose the folder yourself. Green text says **"✓ Library found"**; red text says it is not a library.
2. **Offers to create a library** if none is found (see below).
3. **Loads the list of regions** from Geofabrik. This is the live list of everything Geofabrik offers (hundreds of regions). A copy is kept in the cache so the window still opens offline.
4. **Checks for updates**, if you already have regions installed.

### When Lastbook has no library yet

Lastbook can only start from a library, and its own setup offers only US state maps. If you installed Lastbook but never completed that setup, this program finds no library and asks:

> **Create a Lastbook library?** Yes = create it in the usual place, No = choose another folder, Cancel = not now.

It then creates an **empty library** (a folder named `LastbookData` with `library-data/catalog.json` holding an empty list) and tells Lastbook to use it by writing Lastbook's settings file (`settings.json` in Lastbook's settings folder; it is created if missing, and any other entries in it are kept). The usual place is the same one Lastbook itself would use: `~/.local/share/Lastbook/LastbookData` on Linux, `%LOCALAPPDATA%\Lastbook\LastbookData` on Windows, and `~/Library/Application Support/Lastbook/LastbookData` on macOS. An existing library is never overwritten. If you answer Cancel, press **Create library…** (it appears next to *Browse…* whenever no library is found) to do it later, or run `lastbook_map_downloader.py create-library`.

The empty library contains no Lastbook books or articles: the maps and the search come from this program. Close Lastbook, install a map, and open Lastbook again. This was checked against Lastbook's own library-detection code, not against the packaged application on every system.

If the live list cannot be loaded, a **red warning** at the top says why, and the list shows only a built-in set of the 27 European Union countries under a stand-in "Europe" entry. Press **Refresh list** to try again, or **Self-test** to see what is wrong (section 12).

---

## 5. The window, part by part

The window opens at the size its contents need, but never larger than your screen: on a large screen about 900 × 780 pixels, on a small laptop screen smaller, with the region list and the log shrinking first, so the bottom row (About, Donate) is always visible. You can resize it. On Windows the program draws at the screen's real resolution, so text stays sharp on scaled displays.

From top to bottom:

| Area | What it is |
|---|---|
| **Your Lastbook library** | The folder that will be changed. Edit it or press **Browse…**. **Create library…** appears when none is found. |
| **Search regions** | Type part of a name, an id or a country code. The list shows matching regions, each with its full path (for example *Europe › Greece*). |
| **Continent menu** | *All continents*, or one continent: shows only that part of the world. |
| **Only installed** | Shows only what you have installed, including regions that Geofabrik's list no longer has. |
| **Refresh list** | Loads the list from Geofabrik again. |
| **Region list** | A tree: continents at the top, then countries, then sub-regions. Each row has a checkbox, a **Status** and a **Built** date. |
| **N regions ticked** | How many you have ticked, and a red warning if two ticked regions overlap. |
| **Tick all shown / Untick all** | Quick selection (section 6). |
| **Draw buildings** | Adds building outlines. Off by default: it makes the map much larger and slower to build. |
| **Make street names searchable** | **On by default.** Adds street names to Lastbook's search (section 10). |
| **Self-test** | Runs the checks in section 12. |
| **Use my own file…** | Use an `.osm.pbf` file you downloaded yourself, for the one ticked region. |
| **Install / update selected** | Installs the ticked regions; for a region that is already installed, rebuilds it. |
| **Remove selected** | Removes the ticked, installed regions. |
| **Check for updates** | Asks Geofabrik whether newer data exists for what you have. |
| **Update all** | Rebuilds every region that has newer data or needs a rebuild. |
| **Restore previous map** | Removes everything this program installed and puts back the map the library had before. |
| **Cancel** | Stops the work in progress; nothing is changed. |
| **Quit** | Closes the program. |
| **Progress bar, status line, log** | What is happening now, and a record of every step and every check (✓ passed, ✗ failed). |
| **Footer** | *GH IT Services – current year*, the OpenStreetMap attribution line, an **About / Licences** button (left) and a **♥ Donate** button (right). |

### Status column

| Status | Meaning |
|---|---|
| (blank) | Not installed. |
| **Installed** | Installed; update status not checked yet. |
| **Installed, up to date** | Geofabrik's current checksum matches what you built from. |
| **Update available** | Geofabrik has newer data. |
| **Rebuild for islands and coasts** | The data is the same, but this version of the program builds more from it (islands, sea). Rebuild it once. |

---

## 6. Choosing regions

- **Tick a region** by clicking its row (not the little arrow that opens a branch), or select it and press the space bar. A ☑ means ticked.
- **Continents and countries are separate downloads.** Ticking *Europe* means Geofabrik's single Europe file (tens of gigabytes), not the sum of the countries. In practice, tick countries.
- **Do not tick a region together with a region inside it** (Europe and Greece, or Germany and Bavaria). The data would be drawn twice. A red warning appears, and the install is refused.
- **Tick all shown** ticks, depending on what you see: with a continent chosen in the menu and no search, the *countries* of that continent; with a search or *Only installed*, the matching regions (never a region together with one inside it). With neither, it does nothing, so you cannot tick the whole world by accident.
- Entries marked as stand-ins (when the live list could not load) cannot be ticked.

---

## 7. Installing maps step by step

1. Close Lastbook.
2. Tick one or more regions. Start with a small one (for example Cyprus or Malta) to see how it works.
3. Leave **Make street names searchable** on, or turn it off for a smaller result. Leave **Draw buildings** off unless you need them.
4. Press **Install / update selected**.
5. If the downloads add up to more than **1 GB**, the window asks you to confirm first. (The command line does not ask.)
6. Wait. The status line shows the stage: downloading (with a checksum check), reading relations, ways and nodes, building shapes, merging, checking, and adding names to search.
7. When it finishes, the log lists every check with ✓ or ✗, and a message says whether everything passed.
8. Open Lastbook and look at the map and try the search.

### What happens inside

For each region the program downloads Geofabrik's extract (kept in the cache, so a rebuild needs no new download), verifies it, and builds a **separate file for that region**. When all regions are built and checked it **merges** them into one map, checks the merged map, and only then puts it in place. Then it adds the names to Lastbook's search.

### Where the files go

All changes are inside your library, in `derived/geo/`:

| File | Purpose |
|---|---|
| `national.sqlite` | The merged map that Lastbook draws. |
| `national.sqlite.before-eu` | A copy of the map that was there before the first install, kept for **Restore**. (The suffix is a historical name.) |
| `map.sqlite` | An empty companion file the program creates if missing; Lastbook will not draw a tile without it. |
| `places.sqlite` | Lastbook's own search index. This program adds rows to it; each row's source reads *OpenStreetMap (Region name)*. Existing rows are not touched. |
| `geofabrik-maps.json` | This program's record of what is installed: checksums, build dates, options. |
| `regions/` | One finished file per installed region. |

The program also removes Lastbook's map status note and tile cache when the map changes, so that Lastbook draws the new map. Downloads and the region-list copy are kept in the **cache folder**: `~/.cache/lastbook-maps` (Linux), `~/Library/Caches/lastbook-maps` (macOS), `%LOCALAPPDATA%\lastbook-maps` (Windows). You can delete the cache folder at any time to free space; the next rebuild will download again.

> **Important:** the merged map **replaces** the library's detailed map (the US map, if that is what the library had). Restore puts it back.

---

## 8. What the map contains

| Drawn | Notes |
|---|---|
| Roads | By class (motorway down to footpath, track, steps), with names. Minor roads appear at higher zoom. |
| Railways | Rail, light rail, subway, tram, narrow gauge. |
| Rivers, streams, canals, drains | Named where OpenStreetMap has a name. |
| Lakes, reservoirs, wetlands, beaches | As areas. |
| Land use and parks | Parks, recreation grounds, cemeteries, forest, grass, scrub, farmland, orchards, vineyards, residential, commercial, industrial, military, quarries, landfill, nature reserves, protected areas. |
| Place names | Cities, towns, villages, hamlets, suburbs, islands and so on. |
| Help points | Hospitals, clinics, doctors, pharmacies, dentists, vets, fire stations, police, drinking water, fountains, toilets, shelters, community centres, town halls, schools, libraries, supermarkets, shops, post offices, camp sites, fuel, springs and more. |
| Islands | Every island whose coastline closes on itself, drawn as land. |
| The sea | For regions where **every** coastline closes (an island, or a country made only of islands), the whole sea is drawn, so that Lastbook's coarse world outline no longer shows through. |
| Buildings | Only if you ticked **Draw buildings**. |

Small features (small parks, buildings) appear only when you zoom in, as in the rest of Lastbook.

### About coastlines

Lastbook has a very coarse built-in outline of the world. In a mainland country, the coast still comes from that outline, so near the sea you may see straight-cut edges or a small amount of land where there is sea. Islands and all-island regions are accurate. A complete fix for mainland coasts needs the region's boundary polygon and a larger calculation; it is not in this version. While the program builds, the status line says when a region's mainland coast is left to the world outline.

---

## 9. Checks – what "installed successfully" means

After every install and update, and after a removal that leaves regions installed, the program checks:

1. **The download matches Geofabrik's checksum** (MD5).
2. **Each region's file** opens and passes SQLite's integrity check, has the required tables, contains roads, and a sample road decodes to coordinates inside its own bounds.
3. **The merged map** passes the same checks, and holds **exactly** the sum of the regions' shapes and points.
4. **The installed file** is checked again after it is put in place. If this fails, the previous map is put back automatically.
5. **Lastbook's search**: the number of names added matches what was built, and a search for one of the names finds it.

Any failure shows as ✗ with the reason, and the message *"Nothing was changed in your library"* or *"the previous map was kept"*.

---

## 10. Searching in Lastbook

After an install, Lastbook's **"Find a town, ZIP or place"** box finds the new places. For each region the program adds:

- **Places** (cities, towns, villages…) and **help points** (hospitals, pharmacies…) that have a name.
- **Street names**, if **Make street names searchable** was on: one entry per street name for each area of roughly 10 km, so a street that exists in several towns appears for each.

**Latin letters.** For names written in other scripts the program also stores a Latin form, which Lastbook's search can match: the English name from OpenStreetMap (`name:en`, or `int_name`) when it exists, and otherwise an automatic transliteration for **Greek and Cyrillic** (for example *Αθήνα* is also found as *Athina*). For other scripts (Arabic, Chinese, Japanese, Thai and so on) the Latin form exists only where OpenStreetMap supplies an English name.

Search results show *OpenStreetMap (Region name)* as their source. Removing a region removes its names; other names in Lastbook's search are never touched.

---

## 11. Size, time and memory

The program reads OpenStreetMap files with its own code in plain Python, which needs no extra software but is slow compared with specialised tools. In a test it processed about **200,000 map nodes per second**.

| Region size | What to expect |
|---|---|
| Small (Malta, Cyprus, Luxembourg, a small island) | Minutes. A few hundred MB of memory. |
| Medium country | Tens of minutes or more, and a few gigabytes of memory. |
| Large country (Germany, France, Italy, Spain, Poland, and similar) | Hours, and many gigabytes of memory. |
| Continent | Not practical. Tick its countries instead. |
| Whole planet | Out of reach. |

Geofabrik's front page lists the size of every extract; the window also reads the sizes before downloading and asks for confirmation above 1 GB. These figures come from a small test and from Geofabrik's published sizes; they have **not** been measured on a real country extract, so treat them as rough.

---

## 12. Self-test

Press **Self-test** (or run `python3 lastbook_map_downloader.py selftest`). It runs 21 checks on your computer, then up to four more that need the internet, and ends with a line such as *"24 of 25 checks passed. To fix first: …"*. The first ✗ is the one to fix. `selftest --offline` runs only the 21 checks that stay on your computer (this is what the project's automatic tests use).

**The 21 checks on your computer** use a temporary folder and a small web server on your own computer, and never touch your library. Each one is shown as its own ✓ or ✗ line:

1. Python is 3.9 or later.
2. SQLite has R-tree (the map index).
3. SQLite has FTS5 (Lastbook's search).
4. tkinter (the window) is available.
5. The licence text is present, and the donation link is either unset or a web address.
6. An empty Lastbook library can be created and Lastbook told about it, and Lastbook's other settings are kept.
7. An existing library is never overwritten.
8. The system `curl` (the fallback when Python cannot verify a certificate, section 17) can fetch a file and read its headers. (If `curl` is not installed this check says so and passes.)
9. The list of regions is read from `id` and `parent`, not from the URLs, and HTML such as `<br />` is cleaned out of names.
10. Download, checksum, build, merge and install of a made-up region.
11. A closed coastline becomes an island; a clockwise one does not.
12. Where every coastline closes, the sea around the islands is made too.
13. Lastbook's search finds a town by its English and its Greek name.
14. Street names are searchable (on by default).
15. The names that were already in Lastbook's search are still there.
16. An unchanged extract is reported as up to date.
17. A changed extract is reported as an update.
18. Updating rebuilds it, and it is then up to date.
19. Europe is refused while a region inside it is installed (it would be drawn twice).
20. Restore removes the regions and puts the earlier map back.
21. Restore removes the region's names from search and keeps the others.

**The checks that need the internet** (skipped with `--offline`): Python can verify Geofabrik's certificate (or the system `curl` can, in which case downloads use curl automatically); the live list of regions loads; the continents are present; and a checksum can be fetched. If these fail, the message tells you why (no connection, blocked, certificate problem); until the live list loads, the window shows only the 27 EU countries.

---

## 13. Updates, removal and restore

- **Check for updates** compares each installed region's stored checksum with Geofabrik's current one. It runs by itself when the window opens.
- **Update all** (or ticking regions and pressing **Install / update selected**) rebuilds regions with newer data. The options you chose earlier (streets, buildings) are kept for updates.
- **Remove selected** removes a region's file and its search names, then rebuilds the merged map from the regions that remain. If none remain, the previous map comes back.
- **Restore previous map** removes **everything** this program installed, including all search names it added, and puts back `national.sqlite.before-eu`.

If you use Lastbook's own setup later and it replaces the map, install here again.

---

## 14. Command line

Everything is available without the window:

```
python3 lastbook_map_downloader.py                       open the window
python3 lastbook_map_downloader.py list [words]          regions on offer
python3 lastbook_map_downloader.py installed             what is installed, and update status
python3 lastbook_map_downloader.py install greece cyprus [--no-streets] [--buildings] [--data FOLDER] [--pbf FILE]
python3 lastbook_map_downloader.py update [region ...]   rebuild what has newer data (all, if none named)
python3 lastbook_map_downloader.py remove cyprus
python3 lastbook_map_downloader.py restore
python3 lastbook_map_downloader.py selftest [--offline]
python3 lastbook_map_downloader.py create-library [--path FOLDER] [--no-remember]   make an empty Lastbook library
python3 lastbook_map_downloader.py about                       version, licence, attribution, donation link
python3 lastbook_map_downloader.py --version
```

- A region can be named by its Geofabrik id (`greece`), its name (`Greece`) or an EU code (`EU-GR`). `list` shows the ids.
- `--data FOLDER` names the library if it cannot be found automatically.
- `--pbf FILE` installs from a file you already have (for one region only).
- `--offline` (with `selftest`) skips the checks that need the internet.
- The exit code is 0 on success and 1 on failure, so the commands can be used in scripts.

---

## 15. Privacy and network use

- The program contacts **only `download.geofabrik.de`**: the region list, the checksum files, a size query before an install started from the window, and the downloads.
- It identifies itself as `LastBookMapDownloader/<version>` and makes one request at a time.
- If Python cannot verify Geofabrik's security certificate (common on Windows and macOS), the program asks your system's own `curl` to make the same request. It does **not** turn certificate checking off. Only `download.geofabrik.de` is contacted either way.
- It sends **no information about you or your library**, has no telemetry, and does not contact Lastbook's servers.
- Everything else happens on your computer.

---

## 16. Licence, data, attribution and donations

### The program

LastBook Map Downloader is released under the **MIT License**, © 2026 GH IT Services (file `LICENSE`). It is an **independent tool, not made, approved or endorsed by Lastbook**, and it is provided **"as is", without warranty**: you use it at your own risk. It changes files in your Lastbook library, so it keeps a copy of the previous map and has a **Restore** button; keep your own backup of anything you cannot afford to lose.

### The map data

The map data is © **OpenStreetMap contributors**, available under the **Open Database Licence (ODbL) 1.0**. Extracts are provided by **Geofabrik**. The window always shows the attribution line at the bottom, and the program records the source in each built file.

- **Using the program for yourself or inside your organisation** needs no more than that attribution.
- **Sharing or selling files built with this program** (for example the merged map, the region files, or the OpenStreetMap rows added to Lastbook's search) is redistribution of a *derived database*. Then you must keep the attribution and offer that database under the ODbL (share-alike). Read `THIRD_PARTY_NOTICES.md` first, and take advice if you plan to distribute the combined `places.sqlite`.
- Geofabrik's download service is free; please be considerate. If many people in one organisation will use this program, consider hosting your own mirror of the extracts you need.

### Third-party notices

The **About / Licences** button in the window opens a window with three tabs (*About*, *Licence*, *Third-party notices*) and the buttons **OpenStreetMap copyright** (opens openstreetmap.org/copyright in your browser), **Donate** and **Close**; the full text of the notices is in `THIRD_PARTY_NOTICES.md`. The program uses only Python's standard library and includes no third-party packages. Lists of map classes were adapted from Lastbook (MIT).

### Donations

If you find the program useful, the **♥ Donate** button (bottom right, and in the About window) opens the publisher's donation page in your browser. Donating is optional and changes nothing in the program. (If the publisher has not set the page up yet, the button says so.) *For the publisher:* write the page address on the first line of a file named `donate_url.txt` next to the program, or set `DONATE_URL` near the top of `lastbook_map_downloader.py`; the address must start with `https://`.

## 17. Troubleshooting

| Symptom | Likely cause and remedy |
|---|---|
| Red warning "Not the full list", only EU countries listed | The live list did not load. Press **Self-test**; the last check says why. Check your connection, firewall or proxy. |
| "No Lastbook library here" | The folder has no `library-data/catalog.json`. Press **Create library…** to make an empty one (Lastbook's own setup offers only US state maps), or press **Browse…** and choose an existing library. |
| "CERTIFICATE_VERIFY_FAILED" / "SSL certificate verify failed" | Python could not verify Geofabrik's certificate. The program then tries the system `curl` automatically; if the message still appears, curl failed too. **Windows:** open https://download.geofabrik.de in your browser once, run Windows Update, and try again; on a work network or with antivirus that inspects HTTPS, ask IT to add its root certificate to Windows. **macOS:** in Applications open the *Python 3.x* folder and double-click *Install Certificates.command*. **Linux:** install the `ca-certificates` package. The self-test says which of Python and curl works. |
| The Windows installer says Python's SQLite lacks R-tree or FTS5 | Fixed in version 2.7 (older installers passed their test through the command line, where Windows PowerShell removed the quotation marks). If it still appears, the message under it is Python's own error text: send it, or reinstall Python from python.org keeping "tcl/tk and IDLE" ticked. |
| The window does not open | tkinter is missing. Linux: install `python3-tk`. Windows: reinstall Python with "tcl/tk and IDLE". macOS: use a Python with Tk 8.6 (section 3). |
| "Download failed … 404" | The file has moved. Download it from Geofabrik in a browser and use **Use my own file…**. |
| "does not match Geofabrik's checksum" | The download was damaged. Try again. |
| "installing both would draw the same data twice" | A ticked region contains another (Europe and Greece). Remove one. |
| "Less than 1 GB of free disk space" | Free space in the library or cache folder. |
| The map still looks old in Lastbook | Close and reopen Lastbook. If its setup replaced the map, install again here. |
| Straight-cut coast, or land where there is sea, near a mainland coast | Expected in this version (section 8). Islands and all-island regions are accurate. |
| A region says "Rebuild for islands and coasts" | Press **Update all** (or tick it and press **Install / update selected**). |
| Very slow, or "out of memory" | The region is too large for plain Python (section 11). Use smaller regions. |
| The program stops with an unexpected error | The library is not changed. Run **Self-test** and keep its output. |

---

## 18. Known limits

- No terrain, no house-number addresses, no accurate mainland coast.
- Plain-Python reading is slow and memory-hungry for large regions.
- A multipolygon cut by the edge of an extract is dropped, not guessed.
- Tested on small made-up extracts, a made-up catalogue served from the same computer, and Lastbook's own map server, on Linux. **Not yet run on a real country extract by the author**, and the Windows and macOS installers were checked only in simulation.
- Overlapping regions are refused, not merged.
- Lastbook's own setup may replace the map files; if so, install again here.
- The empty library the program can create has been checked against Lastbook's own library-detection code, not against the packaged application on every system.

---

## 19. Glossary

| Term | Meaning |
|---|---|
| **Library** | The Lastbook data folder (it contains `library-data/catalog.json`). |
| **Region** | One extract Geofabrik offers: a continent, country or sub-region. |
| **Extract** | The `.osm.pbf` data file for a region. |
| **Merged map** | The single file `national.sqlite` that Lastbook draws, made from all installed regions. |
| **Help point** | A map pin for something useful in an emergency or daily life: hospital, pharmacy, fuel, water. |
| **Checksum (MD5)** | A fingerprint used to confirm a download is complete and undamaged. |

---

*LastBook Map Downloader 2.8 · GH IT Services*
