#!/usr/bin/env bash
# LastBook Map Downloader - dependency installer for macOS (GH IT Services)
#
# Double-click this file in Finder (or run it in Terminal). If macOS says it cannot be opened, right-click it, choose Open, and
# confirm; or run once in Terminal:  chmod +x install_macos.command
#
# What it does: looks for a Python 3.9+ that has tkinter with Tk 8.6 or newer (the Python that ships with macOS has an old Tk 8.5 that
# is unreliable, so it is not used); if none is found it offers to install one with Homebrew, or opens the python.org download page;
# checks the SQLite features the program needs (R-tree, FTS5); creates "LastBook Map Downloader.app" in ~/Applications; and offers
# to run the self-test.
#
# Usage:  ./install_macos.command [--yes] [--dry-run] [--no-launcher] [--self-test]

set -u
APP_NAME="LastBook Map Downloader"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SCRIPT="$HERE/lastbook_map_downloader.py"
ASSUME_YES=0; DRY=0; LAUNCHER=1; SELFTEST=ask

for arg in "$@"; do
  case "$arg" in
    -y|--yes) ASSUME_YES=1 ;;
    --dry-run) DRY=1 ;;
    --no-launcher) LAUNCHER=0 ;;
    --self-test) SELFTEST=yes ;;
    -h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg"; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
ok()   { printf '  [ OK ] %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; }
note() { printf '  [ .. ] %s\n' "$*"; }
run()  { if [ "$DRY" -eq 1 ]; then printf '  [dry-run] %s\n' "$*"; else "$@"; fi; }
ask()  { if [ "$ASSUME_YES" -eq 1 ]; then return 0; fi
         if [ ! -t 0 ]; then return 1; fi
         read -r -p "$1 [y/N] " reply; case "$reply" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac; }
finish() { if [ -t 0 ] && [ "$ASSUME_YES" -eq 0 ]; then read -r -p "Press Return to close. " _; fi; }

say ""
say "== $APP_NAME: dependency installer (macOS) =="
if [ "$(uname -s)" != "Darwin" ] && [ "${LB_SKIP_OS_CHECK:-0}" != "1" ]; then
  bad "This installer is for macOS (this system is $(uname -s))."; exit 1
fi
[ -f "$SCRIPT" ] || { bad "lastbook_map_downloader.py is not next to this installer ($HERE)."; finish; exit 1; }

py_ok()     { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; }
tk_ok()     { "$1" -c 'import sys, tkinter; sys.exit(0 if tkinter.TkVersion >= 8.6 else 1)' >/dev/null 2>&1; }
tk_any()    { "$1" -c 'import tkinter' >/dev/null 2>&1; }
sqlite_ok() { "$1" - >/dev/null 2>&1 <<'PY'
import sqlite3
c = sqlite3.connect(":memory:")
c.execute("CREATE VIRTUAL TABLE t USING rtree(id, a, b)")
c.execute("CREATE VIRTUAL TABLE f USING fts5(x)")
PY
}

PY=""; PY_NO_TK=""
find_python() {
  PY=""; PY_NO_TK=""
  local cands=""
  for p in /opt/homebrew/bin/python3 /usr/local/bin/python3 \
           /Library/Frameworks/Python.framework/Versions/Current/bin/python3 \
           /opt/homebrew/bin/python3.13 /opt/homebrew/bin/python3.12 /opt/homebrew/bin/python3.11 \
           /usr/local/bin/python3.13 /usr/local/bin/python3.12 /usr/local/bin/python3.11 \
           "$(command -v python3 2>/dev/null || true)" /usr/bin/python3; do
    [ -n "$p" ] && [ -x "$p" ] && cands="$cands $p"
  done
  for p in $cands; do
    py_ok "$p" || continue
    if tk_ok "$p"; then PY="$p"; return 0; fi
    [ -z "$PY_NO_TK" ] && PY_NO_TK="$p"
  done
  return 1
}

say ""
say "1. Checking what is installed"
NEED=0
if find_python; then
  ok "Python $("$PY" -c 'import sys; print(sys.version.split()[0])') with Tk $("$PY" -c 'import tkinter; print(tkinter.TkVersion)') ($PY)"
  if sqlite_ok "$PY"; then ok "SQLite has R-tree and FTS5 (the map index and Lastbook's search)"; else bad "This Python's SQLite lacks R-tree or FTS5"; NEED=1; fi
else
  NEED=1
  if [ -n "$PY_NO_TK" ]; then bad "Python found ($PY_NO_TK) but without tkinter, or with the old Tk 8.5"; else bad "Python 3.9 or later was not found"; fi
fi

if [ "$NEED" -eq 1 ]; then
  say ""
  say "2. Installing what is missing"
  if command -v brew >/dev/null 2>&1; then
    note "Homebrew found. It can install Python 3.12 with tkinter (formula: python-tk@3.12)."
    if [ "$DRY" -eq 1 ] || ask "Run:  brew install python-tk@3.12 ?"; then
      run brew install python-tk@3.12 || { bad "Homebrew reported an error."; finish; exit 1; }
    else
      say "Nothing installed."; finish; exit 1
    fi
    if [ "$DRY" -eq 0 ]; then
      if find_python && sqlite_ok "$PY"; then ok "Python with tkinter is installed now: $PY"; else bad "Still missing after installing. Open a new Terminal and run this installer again."; finish; exit 1; fi
    fi
  else
    note "Homebrew was not found. The simplest route is the official Python installer, which includes Tk 8.6:"
    note "  https://www.python.org/downloads/macos/"
    if [ "$DRY" -eq 1 ]; then note "would open that page in your browser"
    elif ask "Open that page in your browser now?"; then open "https://www.python.org/downloads/macos/"; fi
    say "Install Python, then run this installer again."
    finish; exit 1
  fi
else
  say ""
  say "2. Nothing to install"
fi

say ""
say "3. Launcher"
if [ "$LAUNCHER" -eq 1 ] && [ -n "$PY" ]; then
  APPDIR="$HOME/Applications/$APP_NAME.app"
  if [ "$DRY" -eq 1 ]; then
    note "would create $APPDIR"
  else
    mkdir -p "$APPDIR/Contents/MacOS"
    cat > "$APPDIR/Contents/MacOS/LastBookMapDownloader" <<LAUNCH
#!/bin/sh
exec "$PY" "$SCRIPT" "\$@"
LAUNCH
    chmod +x "$APPDIR/Contents/MacOS/LastBookMapDownloader"
    cat > "$APPDIR/Contents/Info.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>LastBook Map Downloader</string>
  <key>CFBundleDisplayName</key><string>LastBook Map Downloader</string>
  <key>CFBundleExecutable</key><string>LastBookMapDownloader</string>
  <key>CFBundleIdentifier</key><string>com.ghitservices.lastbookmapdownloader</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>CFBundleShortVersionString</key><string>2.8</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
    ok "Application: $APPDIR (open it from Finder, or drag it to the Dock)"
  fi
else
  note "Skipped"
fi

say ""
say "4. Self-test"
if [ "$DRY" -eq 1 ]; then note "would offer to run: $PY $SCRIPT selftest"
elif [ "$SELFTEST" = "yes" ] || ask "Run the self-test now? It builds a tiny test map and tries to reach Geofabrik (needs the internet)."; then
  "$PY" "$SCRIPT" selftest
else
  note "Skipped. Run it any time:  $PY $SCRIPT selftest"
fi

say ""
say "Done. Start the program from ~/Applications ($APP_NAME), or with:  $PY $SCRIPT"
finish
