# Changelog

All notable changes to LastBook Map Downloader. Newest first. The version is `VERSION` in `lastbook_map_downloader.py`; the user manual, this file and `install_macos.command` must carry the same number (the tests check it).

## [2.8] - 2026-11-28

### Added
- GitHub project files: README, CONTRIBUTING, SECURITY, issue and pull-request templates, continuous integration, release workflow and `scripts/make_release.py`.
- A test suite (`tests/`): engine, installers, window fit, and a check that the user manual matches the program (versions, commands, options, buttons, number of self-test checks).
- `selftest --offline` runs only the checks that stay on your computer.

### Changed
- **The window now opens at the size its contents need, never larger than the screen**, so the bottom row (About, Donate) is always visible, including on small laptop screens and with Windows display scaling. The list and the log shrink first. On Windows the program draws at the screen's real resolution (DPI-aware).
- The user manual was brought up to date and its list of self-test checks matches the program exactly.

## [2.7] - 2026-11-26

### Added
- **Creates an empty Lastbook library** when none exists (start-up offer, **Create library…** button, `create-library` command), so Lastbook can start without choosing a US map in its own setup. Uses Lastbook's own folders and settings file; never overwrites an existing library.
- **Certificate fallback:** when Python cannot verify Geofabrik's certificate ("SSL certificate verify failed"), requests and downloads are done by the system `curl`, which uses the operating system's own certificate store. Verification is never turned off. The self-test reports which of the two works.

### Fixed
- The Windows installer reported "SQLite lacks R-tree or FTS5" for a good Python, because Windows PowerShell 5.1 strips double quotes from arguments. Checks now run from temporary files and show Python's real error text.

## [2.6] - 2026-11-25

### Added
- MIT licence, `THIRD_PARTY_NOTICES.md`, **About / Licences** window, **Donate** button (`DONATE_URL` or `donate_url.txt`), `about` command, OpenStreetMap attribution in the window.

## [2.5] - 2026-11-24

### Changed
- Renamed to **LastBook Map Downloader**; footer "GH IT Services - year".

### Added
- Dependency installers for Windows, Linux and macOS; the first user manual.

## [2.4] - 2026-11-23

### Added
- The sea around regions whose coastlines all close (Cyprus, Malta, Iceland…), drawn so that Lastbook's coarse world outline no longer shows straight-cut land.

## [2.3] - 2026-11-22

### Added
- Islands from closed coastline rings. Regions built earlier show "Rebuild for islands and coasts".

## [2.2] - 2026-11-21

### Fixed
- "Only installed" showed nothing for regions installed by older versions: installed regions are now matched to the current list, and regions the list no longer has are still shown.

## [2.1] - 2026-11-20

### Fixed
- Continents were missing in the list: the parent of a region now comes from Geofabrik's `parent` property, not from the shape of the URL (Geofabrik's URLs are not a reliable tree).

## [2.0] - 2026-11-19

### Added
- **Every region Geofabrik offers**, from its live list, with checkboxes, search and continent filter.
- Installed regions, update checks by checksum, removal and restore.
- Place and street names added to Lastbook's own search, with Latin forms for Greek and Cyrillic.
- The first self-test; reading of OpenStreetMap files in plain Python.

## [1.0] - 2026-11-18

- First version: the 27 European Union countries, with a window to install them.
