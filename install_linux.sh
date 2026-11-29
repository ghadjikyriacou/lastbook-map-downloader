#!/usr/bin/env bash
# LastBook Map Downloader - dependency installer for Linux (GH IT Services)
#
# What it does: checks for Python 3.9+, tkinter (the window) and the SQLite features the program needs (R-tree, FTS5); installs
# what is missing with your distribution's package manager (apt, dnf, yum, zypper, pacman or apk); creates a launcher (an
# application-menu entry and a "lastbook-map-downloader" command); and offers to run the self-test.
# It installs nothing from the internet except distribution packages, and nothing at all for what is already there.
#
# Usage:  ./install_linux.sh [--yes] [--dry-run] [--no-launcher] [--self-test] [--help]
#   --yes          do not ask before installing packages
#   --dry-run      show what would be done, change nothing
#   --no-launcher  do not create the menu entry and the command
#   --self-test    run the program's self-test at the end without asking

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
    -h|--help) sed -n '2,15p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) echo "Unknown option: $arg (try --help)"; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
ok()   { printf '  [ OK ] %s\n' "$*"; }
bad()  { printf '  [FAIL] %s\n' "$*"; }
note() { printf '  [ .. ] %s\n' "$*"; }
run()  { if [ "$DRY" -eq 1 ]; then printf '  [dry-run] %s\n' "$*"; else "$@"; fi; }
ask()  { # ask "question" -> 0 for yes
  if [ "$ASSUME_YES" -eq 1 ]; then return 0; fi
  if [ ! -t 0 ]; then return 1; fi
  read -r -p "$1 [y/N] " reply; case "$reply" in y|Y|yes|YES) return 0 ;; *) return 1 ;; esac
}

say ""
say "== $APP_NAME: dependency installer (Linux) =="
[ "$(uname -s)" = "Linux" ] || { bad "This installer is for Linux (this system is $(uname -s))."; exit 1; }
[ -f "$SCRIPT" ] || { bad "lastbook_map_downloader.py is not next to this installer ($HERE)."; exit 1; }

# ---- finding a suitable Python -------------------------------------------------------------------------------------------
py_ok()      { "$1" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 9) else 1)' >/dev/null 2>&1; }
tk_ok()      { "$1" -c 'import tkinter' >/dev/null 2>&1; }
sqlite_ok()  { "$1" - >/dev/null 2>&1 <<'PY'
import sqlite3
c = sqlite3.connect(":memory:")
c.execute("CREATE VIRTUAL TABLE t USING rtree(id, a, b)")
c.execute("CREATE VIRTUAL TABLE f USING fts5(x)")
PY
}
find_python() {
  PY=""
  for c in python3 python3.13 python3.12 python3.11 python3.10 python3.9; do
    p="$(command -v "$c" 2>/dev/null || true)"
    if [ -n "$p" ] && py_ok "$p"; then PY="$p"; return 0; fi
  done
  return 1
}

# ---- package manager -------------------------------------------------------------------------------------------------------
SUDO=""
if [ "$(id -u)" -ne 0 ]; then
  if command -v sudo >/dev/null 2>&1; then SUDO="sudo"; else SUDO=""; fi
fi
PM=""; PKGS=""; INSTALL_CMD=""
detect_pm() {
  if   command -v apt-get >/dev/null 2>&1; then PM="apt";    PKGS="python3 python3-tk";        INSTALL_CMD="$SUDO apt-get install -y $PKGS"
  elif command -v dnf     >/dev/null 2>&1; then PM="dnf";    PKGS="python3 python3-tkinter";   INSTALL_CMD="$SUDO dnf install -y $PKGS"
  elif command -v yum     >/dev/null 2>&1; then PM="yum";    PKGS="python3 python3-tkinter";   INSTALL_CMD="$SUDO yum install -y $PKGS"
  elif command -v zypper  >/dev/null 2>&1; then PM="zypper"; PKGS="python3 python3-tk";        INSTALL_CMD="$SUDO zypper --non-interactive install $PKGS"
  elif command -v pacman  >/dev/null 2>&1; then PM="pacman"; PKGS="python tk";                 INSTALL_CMD="$SUDO pacman -S --noconfirm --needed $PKGS"
  elif command -v apk     >/dev/null 2>&1; then PM="apk";    PKGS="python3 py3-tkinter";       INSTALL_CMD="$SUDO apk add $PKGS"
  fi
}

say ""
say "1. Checking what is installed"
NEED_INSTALL=0
if find_python; then
  ok "Python: $("$PY" -c 'import sys; print(sys.version.split()[0])') ($PY)"
  if tk_ok "$PY"; then ok "tkinter (the window) is available"; else bad "tkinter is missing"; NEED_INSTALL=1; fi
  if sqlite_ok "$PY"; then ok "SQLite has R-tree and FTS5 (the map index and Lastbook's search)"; else bad "This Python's SQLite lacks R-tree or FTS5"; NEED_INSTALL=1; fi
else
  bad "Python 3.9 or later was not found"; NEED_INSTALL=1
fi

# ---- installing what is missing -------------------------------------------------------------------------------------------
if [ "$NEED_INSTALL" -eq 1 ]; then
  say ""
  say "2. Installing what is missing"
  detect_pm
  if [ -z "$PM" ]; then
    bad "No supported package manager found (apt, dnf, yum, zypper, pacman, apk). Install Python 3.9+ with tkinter by hand, then run this again."
    exit 1
  fi
  if [ -z "$SUDO" ] && [ "$(id -u)" -ne 0 ]; then
    bad "Installing packages needs root and 'sudo' is not available. Run this installer as root, or install: $PKGS"
    exit 1
  fi
  note "Package manager: $PM. Packages: $PKGS"
  if [ "$DRY" -eq 1 ] || ask "Install these packages now? ($INSTALL_CMD)"; then
    [ "$PM" = "apt" ] && run $SUDO apt-get update
    # shellcheck disable=SC2086
    run $INSTALL_CMD || { bad "The package manager reported an error."; exit 1; }
  else
    say "Nothing installed. Install them yourself ($PKGS) and run this again."; exit 1
  fi
  if [ "$DRY" -eq 0 ]; then
    hash -r
    if find_python && tk_ok "$PY" && sqlite_ok "$PY"; then ok "Python and tkinter are installed now"; else bad "Still missing after installing: see the messages above."; exit 1; fi
  fi
else
  say ""
  say "2. Nothing to install"
fi

# ---- launcher --------------------------------------------------------------------------------------------------------------
say ""
say "3. Launcher"
if [ "$LAUNCHER" -eq 1 ] && [ -n "${PY:-}" ]; then
  BIN="$HOME/.local/bin"; APPS="$HOME/.local/share/applications"
  run mkdir -p "$BIN" "$APPS"
  if [ "$DRY" -eq 1 ]; then
    note "would write $BIN/lastbook-map-downloader and $APPS/lastbook-map-downloader.desktop"
  else
    printf '#!/bin/sh\nexec "%s" "%s" "$@"\n' "$PY" "$SCRIPT" > "$BIN/lastbook-map-downloader"
    chmod +x "$BIN/lastbook-map-downloader"
    cat > "$APPS/lastbook-map-downloader.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=OpenStreetMap maps for Lastbook (GH IT Services)
Exec=$BIN/lastbook-map-downloader
Terminal=false
Categories=Utility;
DESKTOP
    ok "Application menu entry: $APPS/lastbook-map-downloader.desktop"
    ok "Command: $BIN/lastbook-map-downloader"
    case ":$PATH:" in *":$BIN:"*) ;; *) note "$BIN is not in your PATH; use the menu entry, or add it to PATH." ;; esac
  fi
else
  note "Skipped"
fi

# ---- self-test -------------------------------------------------------------------------------------------------------------
say ""
say "4. Self-test"
if [ "$DRY" -eq 1 ]; then
  note "would offer to run: $PY $SCRIPT selftest"
elif [ "$SELFTEST" = "yes" ] || ask "Run the self-test now? It builds a tiny test map and tries to reach Geofabrik (needs the internet)."; then
  "$PY" "$SCRIPT" selftest
else
  note "Skipped. Run it any time: $PY $SCRIPT selftest"
fi

say ""
say "Done. Start the program from your application menu ($APP_NAME), or with:  $PY $SCRIPT"
