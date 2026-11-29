#!/usr/bin/env python3
"""LastBook Map Downloader: OpenStreetMap maps for Lastbook, from every region Geofabrik publishes. Pick, install, check, update, search.

GH IT Services. Full manual: USER_MANUAL.md, shipped with this file.

  python3 lastbook_map_downloader.py                      opens the window (Linux, macOS, Windows)
  python3 lastbook_map_downloader.py list [words]         the regions on offer (all of Geofabrik's), filtered by words
  python3 lastbook_map_downloader.py installed            what is installed, and whether a newer extract exists
  python3 lastbook_map_downloader.py install greece cyprus [--no-streets] [--data FOLDER] [--pbf FILE]
  python3 lastbook_map_downloader.py update [region ...]  rebuild what has a newer extract (all installed, if none named)
  python3 lastbook_map_downloader.py remove cyprus
  python3 lastbook_map_downloader.py restore              put back the map that was in the library before
  python3 lastbook_map_downloader.py selftest [--offline] checks that everything works on this computer, including the connection to Geofabrik
  python3 lastbook_map_downloader.py create-library       makes an empty Lastbook library, if Lastbook has none (its setup offers only US maps)

Needs only Python 3.9 or later and nothing else: the extracts (.osm.pbf) are read by code in this file, and the window is tkinter,
which comes with Python (Linux: sudo apt install python3-tk). Close Lastbook while it works.

What it does for each region you pick: downloads Geofabrik's extract (download.geofabrik.de, ODbL) and checks it against
Geofabrik's MD5; builds the roads, rivers, lakes, land use, rail, place names and help points; keeps each region as its own file
and merges the regions you have into the library's map (derived/geo/national.sqlite); adds the region's place names, help points
and street names to Lastbook's search (derived/geo/places.sqlite), so "Find a town, ZIP or place" finds them,
also in Latin letters when OpenStreetMap or a transliteration gives them. Then it checks the result, and says so. If a check
fails, the map is not replaced. The map it replaced is kept as national.sqlite.before-eu, and "restore" puts it back.
"Check for updates" compares each installed extract's MD5 with Geofabrik's current one; "update" rebuilds the ones that changed.

Limits, said plainly:
  * No terrain or relief, and no address search: those need other data and other builders.
  * The merged map replaces the library's national map (the US one, if that is what it had). Do not tick a region and a
    region inside it (Europe and Greece): the data would be there twice, so the tool refuses.
  * Reading an extract in plain Python is slow and uses memory (about 200,000 nodes a second in a made-up test). A country
    like Cyprus takes minutes. Germany, France or a continent take hours or more and many gigabytes of memory, and the planet is
    out of reach. The window asks before it starts anything big.
  * Tested on small made-up files, a made-up catalogue served from this computer, and the app's own server; not yet against the
    live Geofabrik server, on a real country extract, or on the packaged app. The catalogue format is taken from Geofabrik's
    published description (index-v1-nogeom.json). If it cannot be fetched, a built-in list of the 27 EU countries is used.
  * A multipolygon whose parts are cut by the edge of an extract is dropped, not guessed.
"""
import argparse
import bisect
import hashlib
import html
import io
import json
import math
import os
import queue
import re
import shutil
import sqlite3
import ssl
import struct
import subprocess
import sys
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import zlib
from array import array
from pathlib import Path

VERSION = '2.8'
APP_NAME = 'LastBook Map Downloader'
PUBLISHER = 'GH IT Services'
ATTRIBUTION = 'Map data (c) OpenStreetMap contributors, Open Database Licence (ODbL) 1.0. Extracts by Geofabrik.'
DISCLAIMER = ('LastBook Map Downloader is an independent tool by GH IT Services. It is not made, approved or endorsed by Lastbook. '
              'It is provided "as is", without warranty of any kind, and you use it at your own risk. Keep a copy of anything you cannot afford to lose.')
# Donations. Put the web address of your donation page between the quotes below (it must start with https://), or write it on the first
# line of a file named donate_url.txt next to this program. Until one of the two is set, the Donate button explains that the page is not
# set up yet.
DONATE_URL = ''
LICENSE_TEXT = """MIT License

Copyright (c) 2026 GH IT Services

Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation files (the
"Software"), to deal in the Software without restriction, including without limitation the rights to use, copy, modify, merge, publish,
distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the Software is furnished to do so, subject to
the following conditions:

The above copyright notice and this permission notice shall be included in all copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF
MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR
ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH
THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.
"""
NOTICES_SUMMARY = """Third-party notices (the full text is in THIRD_PARTY_NOTICES.md, next to this program)

* Map data: (c) OpenStreetMap contributors, Open Database Licence (ODbL) 1.0. https://www.openstreetmap.org/copyright
  Data extracts: Geofabrik GmbH, https://download.geofabrik.de (free download service; the extracts are under the ODbL).
* Lastbook (MIT License, (c) Lastbook contributors): the lists of road, land-use and help-point classes were adapted from Lastbook's
  tools/build_map.py, and this program writes the file formats that Lastbook reads.
* Python, tkinter/Tcl/Tk and SQLite are used but not included in this program.
* Country outlines used for the built-in fallback list: Natural Earth (public domain).

If you share maps built with this program, the ODbL applies to them: keep the attribution, and offer any derived database under the same
licence. Read the licence at https://opendatacommons.org/licenses/odbl/1-0/ . This is not legal advice.
"""


BASE = os.environ.get('LASTBOOK_GEOFABRIK_BASE', 'https://download.geofabrik.de/')
FORMAT = 3                         # 3: the sea round all-island regions; 2: island shapes from coastlines. Regions built before get 'Rebuild' in the list.
HEADERS = {'User-Agent': 'LastBookMapDownloader/%s (OpenStreetMap helper for Lastbook; one polite request at a time)' % VERSION}
BIG_BYTES = 1_000_000_000          # ask before an extract this big



def program_folder():
    try:
        return Path(__file__).resolve().parent
    except NameError:
        return Path.cwd()


def donate_url():
    """The donation page: DONATE_URL, or the first line of donate_url.txt next to the program. Empty if neither is a web address."""
    url = DONATE_URL.strip()
    if not url:
        try:
            lines = (program_folder() / 'donate_url.txt').read_text(encoding='utf-8').strip().splitlines()
            url = lines[0].strip() if lines else ''
        except OSError:
            url = ''
    return url if url.lower().startswith(('https://', 'http://')) else ''


def open_link(url):
    import webbrowser
    return bool(url) and webbrowser.open(url)


def read_text_file(name, fallback):
    try:
        return (program_folder() / name).read_text(encoding='utf-8')
    except OSError:
        return fallback


class _Headers(dict):
    def get(self, key, default=None):
        return dict.get(self, str(key).lower(), default)


class CurlResponse:
    """What fetch() returns when the system curl had to do the request: a small body held in memory, with the headers."""

    def __init__(self, body=b'', headers=None):
        self._body, self.headers, self.status = io.BytesIO(body), _Headers(headers or {}), 200

    def read(self, n=-1):
        return self._body.read(n)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def is_cert_error(exc):
    """True when a request failed because Python could not verify the server's certificate."""
    reason = getattr(exc, 'reason', exc)
    return isinstance(reason, ssl.SSLCertVerificationError) or 'CERTIFICATE_VERIFY_FAILED' in str(exc).upper()


def _no_console():
    return subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0


def curl_fetch(url, timeout=30, method=None):
    """The same request done by the system's curl, which uses the operating system's own certificate store (on Windows, Schannel)."""
    exe = shutil.which('curl')
    if not exe:
        raise OSError('the system "curl" is not available')
    cmd = [exe, '-sS', '-L', '--fail', '--max-time', str(timeout), '-A', HEADERS['User-Agent']] + (['-I'] if method == 'HEAD' else []) + [url]
    done = subprocess.run(cmd, capture_output=True, creationflags=_no_console())
    if done.returncode != 0:
        raise OSError((done.stderr or b'').decode('utf-8', 'replace').strip() or f'curl exited with {done.returncode}')
    if method == 'HEAD':
        blocks = [b for b in done.stdout.decode('utf-8', 'replace').replace('\r', '').split('\n\n') if b.strip()]
        headers = {}
        for line in (blocks[-1].split('\n')[1:] if blocks else []):
            if ':' in line:
                k, v = line.split(':', 1)
                headers[k.strip().lower()] = v.strip()
        return CurlResponse(b'', headers)
    return CurlResponse(done.stdout)


def tls_advice():
    if sys.platform == 'win32':
        return ('Windows may not have the certificate Geofabrik\'s site needs yet: open https://download.geofabrik.de in your browser once, run Windows Update, '
                'and try again. If you are on a work network or use antivirus that inspects HTTPS, ask IT to add its root certificate to Windows.')
    if sys.platform == 'darwin':
        return ('On macOS, Python from python.org needs its certificates installed: open the "Python 3.x" folder in Applications and double-click '
                '"Install Certificates.command", then try again.')
    return 'Install your system\'s CA certificates (for example the "ca-certificates" package) and try again.'


def fetch(url, timeout=30, method=None, allow_curl=True):
    """Every network request goes through here, with a User-Agent that says who is asking. If Python cannot verify the server's certificate
    (common on Windows and macOS), the system curl is tried: it does not turn verification off, it just uses the operating system's own store."""
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=HEADERS, method=method), timeout=timeout)
    except (urllib.error.URLError, ssl.SSLError) as e:
        if allow_curl and is_cert_error(e):
            try:
                return curl_fetch(url, timeout, method)
            except OSError as e2:
                raise OSError(f'{e}; the system curl could not fetch it either ({e2}). {tls_advice()}') from e
        raise


# Offline fallback: the 27 EU countries (key = Geofabrik id). Used only if the catalogue cannot be fetched and none is cached.
# Name, native name, ISO code, map box (west, south, east, north).
EU_FALLBACK = {
    'EU-AT': ('Austria', 'Österreich', 'AT', (9.37, 46.22, 17.3, 49.16)),
    'EU-BE': ('Belgium', 'België / Belgique', 'BE', (2.37, 49.34, 6.53, 51.65)),
    'EU-BG': ('Bulgaria', 'България', 'BG', (22.19, 41.08, 28.76, 44.38)),
    'EU-HR': ('Croatia', 'Hrvatska', 'HR', (13.35, 42.26, 19.56, 46.7)),
    'EU-CY': ('Cyprus', 'Κύπρος / Kıbrıs', 'CY', (32.12, 34.41, 34.75, 35.85)),
    'EU-CZ': ('Czechia', 'Česko', 'CZ', (11.92, 48.4, 18.99, 51.19)),
    'EU-DK': ('Denmark', 'Danmark', 'DK', (7.94, 54.41, 15.31, 57.91)),
    'EU-EE': ('Estonia', 'Eesti', 'EE', (21.68, 57.36, 28.34, 59.83)),
    'EU-FI': ('Finland', 'Suomi', 'FI', (20.47, 59.66, 31.72, 70.23)),
    'EU-FR': ('France', 'France', 'FR', (-5.29, 41.21, 9.71, 51.24)),
    'EU-DE': ('Germany', 'Deutschland', 'DE', (5.7, 47.12, 15.18, 55.22)),
    'EU-GR': ('Greece', 'Ελλάδα', 'GR', (19.22, 34.65, 29.8, 41.9)),
    'EU-HU': ('Hungary', 'Magyarország', 'HU', (15.94, 45.59, 23.03, 48.72)),
    'EU-IE': ('Ireland', 'Éire', 'IE', (-10.63, 51.29, -5.84, 55.54)),
    'EU-IT': ('Italy', 'Italia', 'IT', (6.45, 35.33, 18.67, 47.24)),
    'EU-LV': ('Latvia', 'Latvija', 'LV', (20.81, 55.51, 28.37, 58.23)),
    'EU-LT': ('Lithuania', 'Lietuva', 'LT', (20.77, 53.73, 26.96, 56.6)),
    'EU-LU': ('Luxembourg', 'Lëtzebuerg', 'LU', (5.56, 49.29, 6.66, 50.33)),
    'EU-MT': ('Malta', 'Malta', 'MT', (14.03, 35.65, 14.72, 36.23)),
    'EU-NL': ('Netherlands', 'Nederland', 'NL', (3.19, 50.59, 7.35, 53.71)),
    'EU-PL': ('Poland', 'Polska', 'PL', (13.97, 48.84, 24.3, 54.99)),
    'EU-PT': ('Portugal', 'Portugal', 'PT', (-9.65, 36.81, -6.05, 42.31)),
    'EU-RO': ('Romania', 'România', 'RO', (20.09, 43.5, 29.85, 48.43)),
    'EU-SK': ('Slovakia', 'Slovensko', 'SK', (16.69, 47.6, 22.69, 49.76)),
    'EU-SI': ('Slovenia', 'Slovenija', 'SI', (13.21, 45.27, 16.67, 47.02)),
    'EU-ES': ('Spain', 'España', 'ES', (-9.45, 35.02, 4.49, 43.95)),
    'EU-SE': ('Sweden', 'Sverige', 'SE', (10.95, 55.19, 24.32, 69.19)),
}
EU_SLUG = {'AT': 'austria', 'BE': 'belgium', 'BG': 'bulgaria', 'HR': 'croatia', 'CY': 'cyprus', 'CZ': 'czech-republic',
        'DK': 'denmark', 'EE': 'estonia', 'FI': 'finland', 'FR': 'france', 'DE': 'germany', 'GR': 'greece',
        'HU': 'hungary', 'IE': 'ireland-and-northern-ireland', 'IT': 'italy', 'LV': 'latvia', 'LT': 'lithuania',
        'LU': 'luxembourg', 'MT': 'malta', 'NL': 'netherlands', 'PL': 'poland', 'PT': 'portugal', 'RO': 'romania',
        'SK': 'slovakia', 'SI': 'slovenia', 'ES': 'spain', 'SE': 'sweden'}



# ----------------------------------------------------------------------------------------------------------------- catalogue
def clean_name(text):
    """Geofabrik names carry HTML ('Østlandet<br />(Eastern Norway)'): text only, one line."""
    text = html.unescape(str(text))
    text = re.sub(r'<\s*br\s*/?\s*>', ' ', text, flags=re.I)
    text = re.sub(r'<[^>]*>', '', text)
    return ' '.join(text.split())


def parse_index(data):
    """Geofabrik's index-v1-nogeom.json (a GeoJSON FeatureCollection) into {id: region}. Each feature has properties id (unique),
    parent (the id of the next larger extract), name, iso3166-1:alpha2 and urls.pbf. The parent comes from the `parent` property,
    not from the shape of the URL: Geofabrik's URLs are not a reliable tree (e.g. europe/greece/greece-latest.osm.pbf)."""
    regions = {}
    for feature in data.get('features', []):
        props = feature.get('properties') or {}
        key, url = props.get('id'), (props.get('urls') or {}).get('pbf') or ''
        if not key or not props.get('name'):
            continue
        iso = props.get('iso3166-1:alpha2') or []
        regions[key] = {'key': key, 'name': clean_name(props['name']) or key, 'url': url, 'iso': list(iso) if isinstance(iso, list) else [iso],
                        'parent': props.get('parent') or None}
        if not url.endswith('.osm.pbf'):
            regions[key]['url'], regions[key]['virtual'] = '', True      # a group with no extract of its own: kept so its children stay under it
    for r in regions.values():
        if r['parent'] not in regions or r['parent'] == r['key']:
            r['parent'] = None
    return regions


def fallback_catalog():
    """Offline list: the 27 EU countries under a stand-in 'Europe' that cannot be ticked (its real extract is 30 GB)."""
    regions = {'europe': {'key': 'europe', 'name': 'Europe (incomplete list: Geofabrik could not be reached)', 'url': '', 'iso': [], 'parent': None, 'virtual': True}}
    for code, (name, native, iso, box) in EU_FALLBACK.items():
        key = EU_SLUG[iso]
        regions[key] = {'key': key, 'name': name, 'url': f'{BASE}europe/{key}/{key}-latest.osm.pbf', 'iso': [iso], 'parent': 'europe'}
    return regions


def load_catalog(cache_file, log=lambda text: None):
    """(regions, where it came from). Tries the live index (the small one, then the full one), then the last copy kept, then the
    built-in EU list. When it falls back, `where` starts with 'the' and says why."""
    reason = ''
    for name in ('index-v1-nogeom.json', 'index-v1.json'):
        try:
            with fetch(BASE + name, timeout=60) as r:
                data = json.loads(r.read().decode('utf-8'))
            regions = parse_index(data)
            if regions:
                try:
                    Path(cache_file).parent.mkdir(parents=True, exist_ok=True)
                    Path(cache_file).write_text(json.dumps(data), encoding='utf-8')
                except OSError:
                    pass
                return regions, 'Geofabrik (just now)'
            reason = f'{name} had no regions in it'
        except (OSError, ValueError) as e:
            reason = f'{name}: {e}' + (f' {tls_advice()}' if is_cert_error(e) and 'curl' not in str(e) else '')
        log(f'Could not load the list of regions ({reason}).')
    try:
        regions = parse_index(json.loads(Path(cache_file).read_text(encoding='utf-8')))
        if regions:
            return regions, f'the copy kept from the last time (could not reach Geofabrik: {reason})'
    except (OSError, ValueError):
        pass
    return fallback_catalog(), f'the built-in list of the 27 EU countries (could not reach Geofabrik: {reason})'


def ancestors(catalog, key, stored=None):
    """The ids above `key`, nearest first. Falls back to a list stored when the region was installed."""
    out, seen = [], {key}
    while key in catalog and catalog[key]['parent'] and catalog[key]['parent'] not in seen:
        key = catalog[key]['parent']
        seen.add(key)
        out.append(key)
    if not out and key not in catalog and stored:
        return list(stored)
    return out


def top_of(catalog, key):
    chain = ancestors(catalog, key)
    return chain[-1] if chain else key


def overlaps(keys, catalog, registry=None):
    """Pairs (a, b) where region a contains region b, among keys."""
    registry = registry or {}
    return [(a, b) for b in keys for a in ancestors(catalog, b, (registry.get(b) or {}).get('ancestors')) if a in keys]


def trail(catalog, key):
    names = [catalog[key]['name']] + [catalog[a]['name'] for a in ancestors(catalog, key)]
    return ' › '.join(reversed(names))


def safe(key):
    return key.replace('/', '__')


# ---------------------------------------------------------------------------------------------------------------- the reader
def varints(b, s, e):
    """A packed run of unsigned varints."""
    out = []
    append = out.append
    while s < e:
        c = b[s]
        s += 1
        if c < 128:
            append(c)
            continue
        v, shift = c & 127, 7
        while True:
            c = b[s]
            s += 1
            v |= (c & 127) << shift
            if c < 128:
                break
            shift += 7
        append(v)
    return out


def deltas(values):
    """Packed sint64 deltas to absolute values."""
    out, acc = [], 0
    append = out.append
    for v in values:
        acc += (v >> 1) ^ -(v & 1)
        append(acc)
    return out


def fields(b, s, e):
    """(field number, wire type, value) of a message; a length-delimited value is (start, end)."""
    while s < e:
        c = b[s]
        s += 1
        if c >= 128:
            v, shift = c & 127, 7
            while True:
                c = b[s]
                s += 1
                v |= (c & 127) << shift
                if c < 128:
                    break
                shift += 7
            c = v
        num, wt = c >> 3, c & 7
        if wt == 0:
            c = b[s]
            s += 1
            if c >= 128:
                v, shift = c & 127, 7
                while True:
                    c = b[s]
                    s += 1
                    v |= (c & 127) << shift
                    if c < 128:
                        break
                    shift += 7
                c = v
            yield num, 0, c
        elif wt == 2:
            c = b[s]
            s += 1
            if c >= 128:
                v, shift = c & 127, 7
                while True:
                    c = b[s]
                    s += 1
                    v |= (c & 127) << shift
                    if c < 128:
                        break
                    shift += 7
                c = v
            yield num, 2, (s, s + c)
            s += c
        elif wt == 1:
            s += 8
        elif wt == 5:
            s += 4
        else:
            raise ValueError('not an OpenStreetMap .pbf file (bad protobuf)')


def signed(v):
    return v - (1 << 64) if v >= 1 << 63 else v


def read_blocks(path, progress=None, cancel=None):
    """The decompressed OSMData blocks of a .osm.pbf, in file order."""
    size = os.path.getsize(path)
    with open(path, 'rb') as f:
        head = f.read(4)
        f.seek(0)
        while True:
            raw = f.read(4)
            if not raw:
                return
            if len(raw) < 4:
                raise ValueError('the file is cut short')
            n = struct.unpack('>I', raw)[0]
            if n > 65536:
                raise ValueError('not an OpenStreetMap .pbf file')
            header = f.read(n)
            kind, dsize = b'', 0
            for num, wt, val in fields(header, 0, len(header)):
                if num == 1:
                    kind = header[val[0]:val[1]]
                elif num == 3:
                    dsize = val
            blob = f.read(dsize)
            if len(blob) < dsize:
                raise ValueError('the file is cut short')
            if progress:
                progress(f.tell() / size)
            if cancel and cancel():
                raise Cancelled()
            if kind != b'OSMData':
                continue
            data = None
            for num, wt, val in fields(blob, 0, len(blob)):
                if num == 1:
                    data = blob[val[0]:val[1]]
                elif num == 3:
                    data = zlib.decompress(blob[val[0]:val[1]])
            if data is not None:
                yield data


def block_info(data):
    """(string table, granularity, lat offset, lon offset, [(group start, group end)])"""
    strings, groups, gran, lat0, lon0 = [], [], 100, 0, 0
    for num, wt, val in fields(data, 0, len(data)):
        if num == 1:
            for n2, w2, v2 in fields(data, val[0], val[1]):
                if n2 == 1:
                    strings.append(data[v2[0]:v2[1]].decode('utf-8', 'replace'))
        elif num == 2:
            groups.append(val)
        elif num == 17:
            gran = val
        elif num == 19:
            lat0 = signed(val)
        elif num == 20:
            lon0 = signed(val)
    return strings, gran, lat0, lon0, groups


def group_kind(data, s, e):
    """1 nodes, 2 dense nodes, 3 ways, 4 relations: the first field of a primitive group."""
    c = data[s]
    return c >> 3 if c < 128 else (c & 127 | data[s + 1] << 7) >> 3


def tags_of(strings, keys, vals):
    return {strings[k]: strings[v] for k, v in zip(keys, vals)}


def read_ways(data, s, e, strings):
    """(id, tags, refs) for each way in a group."""
    for num, wt, val in fields(data, s, e):
        if num != 3:
            continue
        wid, keys, vals, refs = 0, (), (), ()
        for n2, w2, v2 in fields(data, val[0], val[1]):
            if n2 == 1:
                wid = v2
            elif n2 == 2:
                keys = varints(data, *v2)
            elif n2 == 3:
                vals = varints(data, *v2)
            elif n2 == 8:
                refs = deltas(varints(data, *v2))
        yield wid, tags_of(strings, keys, vals), refs


def read_relations(data, s, e, strings):
    """(id, tags, [(way id, role)]) for each relation in a group; only way members."""
    for num, wt, val in fields(data, s, e):
        if num != 4:
            continue
        keys, vals, roles, mem, types = (), (), (), (), ()
        for n2, w2, v2 in fields(data, val[0], val[1]):
            if n2 == 2:
                keys = varints(data, *v2)
            elif n2 == 3:
                vals = varints(data, *v2)
            elif n2 == 8:
                roles = varints(data, *v2)
            elif n2 == 9:
                mem = deltas(varints(data, *v2))
            elif n2 == 10:
                types = varints(data, *v2)
        yield tags_of(strings, keys, vals), [(m, strings[r]) for m, r, t in zip(mem, roles, types) if t == 1]


def read_nodes(data, s, e, strings, gran, lat0, lon0):
    """(id, lat, lon, tags or None) for each node in a group; degrees."""
    for num, wt, val in fields(data, s, e):
        if num == 2:
            ids = lats = lons = kv = None
            for n2, w2, v2 in fields(data, val[0], val[1]):
                if n2 == 1:
                    ids = deltas(varints(data, *v2))
                elif n2 == 8:
                    lats = deltas(varints(data, *v2))
                elif n2 == 9:
                    lons = deltas(varints(data, *v2))
                elif n2 == 10:
                    kv = varints(data, *v2)
            if ids is None:
                continue
            f = 1e-9
            j = 0
            for i in range(len(ids)):
                tags = None
                if kv:
                    tags = {}
                    while kv[j] != 0:
                        tags[strings[kv[j]]] = strings[kv[j + 1]]
                        j += 2
                    j += 1
                    tags = tags or None
                yield ids[i], (lat0 + gran * lats[i]) * f, (lon0 + gran * lons[i]) * f, tags
        elif num == 1:
            nid = lat = lon = 0
            keys = vals = ()
            for n2, w2, v2 in fields(data, val[0], val[1]):
                if n2 == 1:
                    nid = (v2 >> 1) ^ -(v2 & 1)
                elif n2 == 2:
                    keys = varints(data, *v2)
                elif n2 == 3:
                    vals = varints(data, *v2)
                elif n2 == 8:
                    lat = (v2 >> 1) ^ -(v2 & 1)
                elif n2 == 9:
                    lon = (v2 >> 1) ^ -(v2 & 1)
            yield nid, (lat0 + gran * lat) * 1e-9, (lon0 + gran * lon) * 1e-9, tags_of(strings, keys, vals) or None


# ------------------------------------------------------------------------------------------------------------------ the map
Q = 1e6
ROAD_Z = {'motorway': 5, 'trunk': 6, 'motorway_link': 10, 'trunk_link': 10, 'primary': 8, 'primary_link': 12,
          'secondary': 10, 'secondary_link': 13, 'tertiary': 11, 'tertiary_link': 13, 'residential': 13,
          'unclassified': 13, 'living_street': 14, 'pedestrian': 14, 'busway': 14, 'service': 15, 'track': 13,
          'footway': 15, 'path': 14, 'cycleway': 14, 'steps': 16, 'bridleway': 14}
PLACE_Z = {'city': 6, 'town': 9, 'suburb': 12, 'village': 11, 'hamlet': 14, 'locality': 14, 'island': 11, 'farm': 15,
           'region': 5, 'county': 7}
LAND = {('leisure', 'park'): 'park', ('leisure', 'recreation_ground'): 'park', ('landuse', 'cemetery'): 'park',
        ('landuse', 'forest'): 'green', ('natural', 'wood'): 'green', ('landuse', 'grass'): 'green',
        ('landuse', 'meadow'): 'green', ('natural', 'scrub'): 'green', ('natural', 'heath'): 'green',
        ('landuse', 'allotments'): 'farm', ('landuse', 'farmland'): 'farm', ('landuse', 'orchard'): 'farm',
        ('landuse', 'vineyard'): 'farm', ('landuse', 'farmyard'): 'farm', ('landuse', 'residential'): 'res',
        ('landuse', 'commercial'): 'com', ('landuse', 'retail'): 'com', ('landuse', 'industrial'): 'ind',
        ('landuse', 'military'): 'ind', ('landuse', 'quarry'): 'ind', ('landuse', 'landfill'): 'ind',
        ('boundary', 'protected_area'): 'park', ('boundary', 'national_park'): 'park', ('leisure', 'nature_reserve'): 'park'}
POI = {('amenity', 'hospital'): 'hospital', ('amenity', 'clinic'): 'clinic', ('amenity', 'doctors'): 'doctors',
       ('amenity', 'pharmacy'): 'pharmacy', ('shop', 'chemist'): 'chemist', ('amenity', 'dentist'): 'dentist',
       ('amenity', 'veterinary'): 'veterinary', ('amenity', 'fire_station'): 'fire_station', ('amenity', 'police'): 'police',
       ('amenity', 'drinking_water'): 'drinking_water', ('man_made', 'water_tower'): 'water_tower',
       ('man_made', 'water_works'): 'water_works', ('amenity', 'fountain'): 'fountain', ('amenity', 'toilets'): 'toilet',
       ('amenity', 'shelter'): 'shelter', ('amenity', 'community_centre'): 'community_centre',
       ('amenity', 'townhall'): 'town_hall', ('amenity', 'school'): 'school', ('amenity', 'library'): 'library',
       ('shop', 'supermarket'): 'supermarket', ('shop', 'convenience'): 'convenience', ('shop', 'doityourself'): 'doityourself',
       ('shop', 'hardware'): 'hardware', ('shop', 'garden_centre'): 'garden_centre', ('amenity', 'post_office'): 'post_office',
       ('tourism', 'camp_site'): 'camp_site', ('man_made', 'wastewater_plant'): 'wastewater_plant',
       ('natural', 'spring'): 'spring', ('amenity', 'courthouse'): 'courthouse', ('amenity', 'embassy'): 'embassy',
       ('amenity', 'nursing_home'): 'nursing_home', ('amenity', 'kindergarten'): 'kindergarten',
       ('amenity', 'college'): 'college', ('amenity', 'university'): 'university', ('shop', 'bicycle'): 'bicycle_shop',
       ('shop', 'car_repair'): 'car_repair', ('amenity', 'fuel'): 'fuel', ('natural', 'beach'): 'beach'}
LINE_KEYS = ('highway', 'waterway', 'railway')


def poi_class(tags):
    for key in ('amenity', 'shop', 'man_made', 'tourism', 'natural'):
        v = tags.get(key)
        if v and (key, v) in POI:
            return POI[(key, v)]
    if tags.get('man_made') == 'tower' and tags.get('tower:type') == 'communication':
        return 'comms_tower'
    return None


def area_class(tags, buildings):
    """(layer, class) a closed way or multipolygon is drawn as, or None."""
    natural, landuse = tags.get('natural'), tags.get('landuse')
    if natural == 'water' or landuse in ('reservoir', 'basin'):
        return 'water', tags.get('water') or landuse or 'water'
    if natural == 'wetland':
        return 'wet', 'wetland'
    if natural == 'beach':
        return 'beach', 'beach'
    if buildings and tags.get('building'):
        return 'bldg', tags['building'] if tags['building'] != 'yes' else ''
    for key in ('leisure', 'landuse', 'natural', 'boundary'):
        k = LAND.get((key, tags.get(key)))
        if k:
            return 'land', k
    return None


def line_class(tags):
    """(layer, class, name, minz) for a road, waterway or railway."""
    h, w, r = tags.get('highway'), tags.get('waterway'), tags.get('railway')
    if h in ROAD_Z:
        return 'road', h, tags.get('name') or tags.get('ref'), ROAD_Z[h]
    if w in ('river', 'stream', 'canal', 'drain'):
        return 'waterway', w, tags.get('name'), 10 if w == 'river' else 13
    if r in ('rail', 'light_rail', 'subway', 'tram', 'narrow_gauge'):
        return 'rail', r, tags.get('name'), 10 if r == 'rail' else 13
    return None


def simplify(flat, tol):
    if len(flat) <= 4 or tol <= 0:
        return flat
    out, px, py = [flat[0], flat[1]], flat[0], flat[1]
    for i in range(2, len(flat) - 2, 2):
        x, y = flat[i], flat[i + 1]
        if abs(x - px) > tol or abs(y - py) > tol:
            out += [x, y]
            px, py = x, y
    return out + [flat[-2], flat[-1]]


def pack(parts):
    """int32 array: number of parts, then for each its point count and x, y deltas (degrees * 1e6), as server.py unpack() reads."""
    a = array('i', [len(parts)])
    for p in parts:
        n = len(p) // 2
        a.append(n)
        lx = ly = 0
        for i in range(n):
            x, y = int(round(p[2 * i] * Q)), int(round(p[2 * i + 1] * Q))
            a.append(x - lx)
            a.append(y - ly)
            lx, ly = x, y
    return a.tobytes()


def bbox(parts):
    xs = [v for p in parts for v in p[0::2]]
    ys = [v for p in parts for v in p[1::2]]
    return min(xs), max(xs), min(ys), max(ys)


def area_z(minx, maxx, miny, maxy, base):
    size = max(maxx - minx, maxy - miny)
    if size <= 0:
        return 17
    return max(base, min(16, int(math.log2(360 / size)) - 4))


def stitch(ways):
    """Join way node lists end to end into closed rings. Rings that do not close (cut by the extract) are dropped."""
    pool = [list(w) for w in ways if len(w) > 1]
    rings = []
    while pool:
        ring = pool.pop()
        while ring[0] != ring[-1]:
            for i, w in enumerate(pool):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[-2::-1]
                elif w[-1] == ring[0]:
                    ring = w[:-1] + ring
                elif w[0] == ring[0]:
                    ring = w[:0:-1] + ring
                else:
                    continue
                pool.pop(i)
                break
            else:
                break
        if ring[0] == ring[-1] and len(ring) >= 4:
            rings.append(ring)
    return rings




def read_header_bbox(path):
    """(west, south, east, north) from the file's header block, or None."""
    with open(path, 'rb') as f:
        raw = f.read(4)
        if len(raw) < 4:
            return None
        n = struct.unpack('>I', raw)[0]
        if n > 65536:
            raise ValueError('not an OpenStreetMap .pbf file')
        header = f.read(n)
        kind, dsize = b'', 0
        for num, wt, val in fields(header, 0, len(header)):
            if num == 1:
                kind = header[val[0]:val[1]]
            elif num == 3:
                dsize = val
        blob = f.read(dsize)
    if kind != b'OSMHeader':
        raise ValueError('not an OpenStreetMap .pbf file')
    data = None
    for num, wt, val in fields(blob, 0, len(blob)):
        if num == 1:
            data = blob[val[0]:val[1]]
        elif num == 3:
            data = zlib.decompress(blob[val[0]:val[1]])
    for num, wt, val in fields(data or b'', 0, len(data or b'')):
        if num == 1:
            box = {}
            for n2, w2, v2 in fields(data, val[0], val[1]):
                box[n2] = (v2 >> 1) ^ -(v2 & 1)
            if len(box) == 4:
                return box[1] * 1e-9, box[4] * 1e-9, box[2] * 1e-9, box[3] * 1e-9        # left, bottom, right, top
    return None


# -------------------------------------------------------------------------------------------------------- Latin letters for search
_GREEK = dict(zip('αβγδεζηθικλμνξοπρσςτυφχψω',
                  ['a', 'v', 'g', 'd', 'e', 'z', 'i', 'th', 'i', 'k', 'l', 'm', 'n', 'x', 'o', 'p', 'r', 's', 's', 't', 'y', 'f', 'ch', 'ps', 'o']))
_GREEK_PAIRS = (('ου', 'ou'), ('γγ', 'ng'), ('γξ', 'nx'), ('γχ', 'nch'))
_GREEK_AF = None
_CYR = dict(zip('абвгдежзийклмнопрстуфхцчшщъыьэюяіїєґ', ['a', 'b', 'v', 'g', 'd', 'e', 'zh', 'z', 'i', 'y', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't',
                                                    'u', 'f', 'kh', 'ts', 'ch', 'sh', 'shch', '', 'y', '', 'e', 'yu', 'ya', 'i', 'yi', 'ye', 'g']))


def latinize(text):
    """'Αθήνα' -> 'Athina', 'Москва' -> 'Moskva'; None for text that is not Greek or Cyrillic (other scripts need name:en)."""
    low = str(text).lower()
    if any('\u0370' <= c <= '\u03ff' for c in low):
        s = ''.join(c for c in unicodedata.normalize('NFD', low) if unicodedata.category(c) != 'Mn')
        for g, l in _GREEK_PAIRS:
            s = s.replace(g, l)
        s = re.sub('([αεη])υ', r'\1v', re.sub('([αεη])υ(?=[κξπστφχψ]|$)', r'\1f', s))
        s = ''.join(_GREEK.get(c, c) for c in s)
    elif any('\u0400' <= c <= '\u04ff' for c in low):
        s = ''.join(_CYR.get(c, c) for c in low)
    else:
        return None
    return ' '.join(w.capitalize() for w in s.split()) or None


def alt_name(tags, name):
    alt = tags.get('name:en') or tags.get('int_name') or latinize(name)
    return alt if alt and alt.lower() != name.lower() else None


# ------------------------------------------------------------------------------------------------------------------ the map
def stitch_all(ways):
    """Like stitch(), but also returns the chains that do not close: (closed rings, open chains)."""
    pool = [list(w) for w in ways if len(w) > 1]
    rings, opened = [], []
    while pool:
        ring = pool.pop()
        while ring[0] != ring[-1]:
            for i, w in enumerate(pool):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[-2::-1]
                elif w[-1] == ring[0]:
                    ring = w[:-1] + ring
                elif w[0] == ring[0]:
                    ring = w[:0:-1] + ring
                else:
                    continue
                pool.pop(i)
                break
            else:
                break
        (rings if ring[0] == ring[-1] and len(ring) >= 4 else opened).append(ring)
    return rings, opened


class Sink:
    """Writes features to a region's database."""

    def __init__(self, db):
        self.db, self.fid, self.pid = db, 0, 0

    def add(self, layer, cls, name, minz, parts):
        if not parts or not parts[0]:
            return
        self.fid += 1
        bx = bbox(parts)
        self.db.execute('INSERT INTO feat VALUES (?,?,?,?,?,?)', (self.fid, layer, cls, name, minz, pack(parts)))
        self.db.execute('INSERT INTO feat_idx VALUES (?,?,?,?,?,?,?)', (self.fid, *bx, minz, 30))
        if self.fid % 100000 == 0:
            self.db.commit()

    def add_poi(self, cls, name, lon, lat):
        self.pid += 1
        self.db.execute('INSERT INTO poi VALUES (?,?,?,?,?)', (self.pid, cls, name, lon, lat))


SCHEMA = """CREATE TABLE feat(id INTEGER PRIMARY KEY, layer TEXT, cls TEXT, name TEXT, minz INTEGER, geom BLOB);
CREATE VIRTUAL TABLE feat_idx USING rtree(id, minx, maxx, miny, maxy, minz, maxz);
CREATE TABLE poi(id INTEGER PRIMARY KEY, cls TEXT, name TEXT, lon REAL, lat REAL);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);"""
PLACE_SCHEMA = "CREATE TABLE placeidx(name TEXT, kind TEXT, detail TEXT, lat REAL, lon REAL, rank INTEGER);"


def convert(pbf, sink, rows, region_name, buildings, streets, report, cancel):
    """One extract into the sink, and search rows (name, kind, detail, lat, lon, rank) into `rows`. Four passes over the file
    (relations, ways, nodes, shapes), so memory is what the ways and the nodes they use need, not every node of the extract."""
    def stage(name, lo, hi):
        return lambda f: report(name, lo + (hi - lo) * f)

    def detail(alt):
        return ' · '.join(x for x in (alt, region_name) if x)

    report('Reading relations', 0.0)
    relations, member_ids = [], set()
    for data in read_blocks(pbf, stage('Reading relations', 0.0, 0.1), cancel):
        strings, gran, lat0, lon0, groups = block_info(data)
        for s, e in groups:
            if group_kind(data, s, e) == 4:
                for tags, members in read_relations(data, s, e, strings):
                    if tags.get('type') not in ('multipolygon', 'boundary'):
                        continue
                    cls = area_class(tags, buildings)
                    poi = poi_class(tags)
                    if cls and members:
                        relations.append((cls, tags.get('name'), poi, members))
                        member_ids.update(m for m, r in members)
    lines, areas, member_refs, need, coast = [], [], {}, array('q'), []
    for data in read_blocks(pbf, stage('Reading ways', 0.1, 0.3), cancel):
        strings, gran, lat0, lon0, groups = block_info(data)
        for s, e in groups:
            if group_kind(data, s, e) != 3:
                continue
            for wid, tags, refs in read_ways(data, s, e, strings):
                if len(refs) < 2:
                    continue
                keep = False
                if tags.get('natural') == 'coastline':
                    coast.append(array('q', refs))
                    need.extend(refs)
                    keep = True
                elif any(k in tags for k in LINE_KEYS):
                    lc = line_class(tags)
                    if lc:
                        lines.append((lc, array('q', refs)))
                        need.extend(refs)
                        keep = True
                elif tags:
                    ac = area_class(tags, buildings) if refs[0] == refs[-1] else None
                    poi = poi_class(tags)
                    if ac or poi:
                        name = tags.get('name')
                        areas.append((ac, name, poi, alt_name(tags, name) if name and poi else None, array('q', refs)))
                        need.extend(refs)
                        keep = True
                if wid in member_ids:
                    member_refs[wid] = array('q', refs)
                    if not keep:
                        need.extend(refs)
    ids = array('q', sorted(need))
    del need
    nlat, nlon = array('i', bytes(4 * len(ids))), array('i', bytes(4 * len(ids)))
    first, last = (ids[0], ids[-1]) if ids else (1, 0)
    bl = bisect.bisect_left
    for data in read_blocks(pbf, stage('Reading nodes', 0.3, 0.9), cancel):
        strings, gran, lat0, lon0, groups = block_info(data)
        for s, e in groups:
            if group_kind(data, s, e) not in (1, 2):
                continue
            for nid, lat, lon, tags in read_nodes(data, s, e, strings, gran, lat0, lon0):
                if first <= nid <= last:
                    i = bl(ids, nid)
                    if i < len(ids) and ids[i] == nid:
                        nlat[i] = int(round(lat * 1e7))
                        nlon[i] = int(round(lon * 1e7))
                if tags:
                    place = tags.get('place')
                    name = tags.get('name')
                    if place in PLACE_Z and name:
                        z = PLACE_Z[place]
                        try:
                            if place in ('city', 'town') and int(tags.get('population', '0').replace(' ', '')) > 300000:
                                z = 5
                        except ValueError:
                            pass
                        sink.add('place', place, name, z, [[lon, lat]])
                        rows.append((name, place, detail(alt_name(tags, name)), lat, lon, 1))
                    cls = poi_class(tags)
                    if cls:
                        sink.add_poi(cls, name, lon, lat)
                        if name:
                            rows.append((name, cls.replace('_', ' '), detail(alt_name(tags, name)), lat, lon, 4))
    report('Building shapes', 0.9)

    def xy(refs):
        flat = []
        for r in refs:
            i = bl(ids, r)
            if i < len(ids) and ids[i] == r and (nlat[i] or nlon[i]):
                flat.append(nlon[i] / 1e7)
                flat.append(nlat[i] / 1e7)
        return flat

    seen = set()
    for (layer, cls, name, minz), refs in lines:
        flat = xy(refs)
        if len(flat) >= 4:
            sink.add(layer, cls, name, minz, [flat])
            if streets and layer == 'road' and name:
                m = (len(flat) // 4) * 2
                key = (name, round(flat[m + 1], 1), round(flat[m], 1))
                if key not in seen:
                    seen.add(key)
                    rows.append((name, 'street', detail(latinize(name)), flat[m + 1], flat[m], 5))
    del lines, seen
    islands, flats = 0, []
    closed, opened = stitch_all(coast)
    for ring in closed:
        flat = xy(ring)
        if len(flat) < 8:
            continue
        area = sum(flat[i] * flat[i + 3] - flat[i + 2] * flat[i + 1] for i in range(0, len(flat) - 3, 2)) / 2
        if area > 0:           # counter-clockwise: land inside. A clockwise ring is water inside land, and is left to the lake shapes.
            flat = simplify(flat, 0.00003)
            sink.add('island', 'island', None, area_z(*bbox([flat]), 3), [flat])
            flats.append(flat)
            islands += 1
    del coast
    sea = False
    if flats and not opened:
        # Every coastline here closes on itself (an island, or a country that is all islands: Cyprus, Malta, Iceland), so the whole sea is
        # known: one sea shape, a rectangle round the islands with each island as a hole. It is drawn before the islands, and it paints
        # over the app's coarse world outline, which would otherwise show straight-cut land where there is sea.
        minx = min(f[i] for f in flats for i in range(0, len(f), 2)) - 0.15
        maxx = max(f[i] for f in flats for i in range(0, len(f), 2)) + 0.15
        miny = min(f[i] for f in flats for i in range(1, len(f), 2)) - 0.15
        maxy = max(f[i] for f in flats for i in range(1, len(f), 2)) + 0.15
        sink.add('ocean', 'ocean', None, 0, [[minx, miny, minx, maxy, maxx, maxy, maxx, miny, minx, miny]] + flats)
        sea = True
    report(f'{islands:,} islands' + (', and the sea around them' if sea else (f' (the mainland coast, {len(opened)} open chains, is not drawn: the app\'s world outline is used)' if opened else '')), 0.95)

    def draw(ac, name, poi, alt, parts):
        parts = [p for p in parts if len(p) >= 8]
        if not parts:
            return
        bx = bbox(parts)
        if poi:
            lon, lat = (bx[0] + bx[1]) / 2, (bx[2] + bx[3]) / 2
            sink.add_poi(poi, name, lon, lat)
            if name:
                rows.append((name, poi.replace('_', ' '), detail(alt), lat, lon, 4))
        if not ac:
            return
        layer, cls = ac
        if layer == 'bldg':
            sink.add(layer, cls, None, 15, [simplify(parts[0], 0.000002)])
            return
        base = {'water': 7, 'wet': 7, 'beach': 10, 'land': 9}[layer]
        tol = 0.00001 if layer in ('water', 'wet', 'land') else 0
        sink.add(layer, cls, name if layer != 'land' else None, area_z(*bx, base), [simplify(p, tol) for p in parts])

    for ac, name, poi, alt, refs in areas:
        draw(ac, name, poi, alt, [xy(refs)])
    del areas
    for ac, name, poi, members in relations:
        outer = [member_refs[m] for m, role in members if role != 'inner' and m in member_refs]
        inner = [member_refs[m] for m, role in members if role == 'inner' and m in member_refs]
        draw(ac, name, poi, alt_name({}, name) if name and poi else None, [xy(r) for r in stitch(outer) + stitch(inner)])


def build_region_db(pbf, out, region_name, buildings=False, streets=False, report=lambda text, fraction: None, cancel=None):
    """One extract into one region database (map shapes, help points, and the search rows). Returns its statistics."""
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_name(out.name + '.part')
    tmp.unlink(missing_ok=True)
    box = read_header_bbox(pbf)
    db = sqlite3.connect(tmp)
    db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;' + SCHEMA + PLACE_SCHEMA)
    sink, rows = Sink(db), []
    convert(pbf, sink, rows, region_name, buildings, streets, report, cancel)
    db.executemany('INSERT INTO placeidx VALUES (?,?,?,?,?,?)', rows)
    db.execute('CREATE INDEX poi_cls ON poi(cls, lon, lat)')
    db.executemany('INSERT INTO meta VALUES (?,?)', [
        ('source', 'OpenStreetMap contributors, extract ' + Path(pbf).name + ' (ODbL 1.0)'), ('region', region_name),
        ('bounds', ','.join(str(x) for x in box) if box else ''), ('built', time.strftime('%Y-%m-%dT%H:%M:%S')),
        ('built_by', APP_NAME + ' ' + VERSION)])
    db.commit()
    db.close()
    os.replace(tmp, out)
    return {'features': sink.fid, 'pins': sink.pid, 'places': len(rows), 'bbox': list(box) if box else None}


# ----------------------------------------------------------------------------------------------------- library and files
def settings_candidates():
    """Where the Lastbook app remembers its library on each system (all are tried)."""
    home = Path.home()
    out = []
    if os.environ.get('XDG_CONFIG_HOME'):
        out.append(Path(os.environ['XDG_CONFIG_HOME']) / 'Lastbook' / 'settings.json')
    out += [home / '.config' / 'Lastbook' / 'settings.json', home / 'Library' / 'Application Support' / 'Lastbook' / 'settings.json']
    for var in ('APPDATA', 'LOCALAPPDATA'):
        if os.environ.get(var):
            out.append(Path(os.environ[var]) / 'Lastbook' / 'settings.json')
    return out


def find_library():
    if os.environ.get('LASTBOOK_DATA'):
        return Path(os.environ['LASTBOOK_DATA'])
    for path in settings_candidates():
        try:
            folder = Path(json.loads(path.read_text(encoding='utf-8'))['library'])
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if (folder / 'library-data' / 'catalog.json').is_file():
            return folder
    return None


def is_library(folder):
    return bool(folder) and (Path(folder) / 'library-data' / 'catalog.json').is_file()


def lastbook_folders():
    """(settings folder, app data folder) exactly as the Lastbook app chooses them (app/main.py app_folders)."""
    if sys.platform.startswith('linux'):
        home = Path.home()
        return (Path(os.environ.get('XDG_CONFIG_HOME') or home / '.config') / 'Lastbook',
                Path(os.environ.get('XDG_DATA_HOME') or home / '.local' / 'share') / 'Lastbook')
    if sys.platform == 'win32':
        local = Path(os.environ.get('LOCALAPPDATA') or Path.home() / 'AppData' / 'Local')
        return Path(os.environ.get('APPDATA') or Path.home() / 'AppData' / 'Roaming') / 'Lastbook', local / 'Lastbook'
    mine = Path.home() / 'Library' / 'Application Support' / 'Lastbook'
    return mine, mine


def default_library_folder():
    return lastbook_folders()[1] / 'LastbookData'


def create_library(folder=None, remember=True, settings_dir=None):
    """Make an empty Lastbook library, so Lastbook starts without its own setup (which offers only US state maps), and tell Lastbook
    where it is. The library holds an empty list of library items (library-data/catalog.json); the maps and the search come from this
    program. Returns (ok, [(ok, text)]). An existing library is never overwritten."""
    folder = Path(folder) if folder else default_library_folder()
    results = []
    try:
        if is_library(folder):
            results.append((True, f'{folder} is already a Lastbook library; it was not changed.'))
        else:
            (folder / 'library-data').mkdir(parents=True, exist_ok=True)
            (folder / 'library-data' / 'catalog.json').write_text('[]', encoding='utf-8')
            (folder / 'library-data' / 'README.txt').write_text(
                'This library was created empty by LastBook Map Downloader, so that Lastbook can start without choosing a US state map.\n'
                'The maps and the search names in it come from OpenStreetMap, installed with that program.\n', encoding='utf-8')
            probe = folder / 'library-data' / '.write-test'
            probe.write_text('x')
            probe.unlink()
            results.append((True, f'Created an empty Lastbook library: {folder}'))
        if remember:
            settings = Path(settings_dir or lastbook_folders()[0]) / 'settings.json'
            try:
                data = json.loads(settings.read_text(encoding='utf-8'))
                data = data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                data = {}
            data['library'] = str(folder)
            settings.parent.mkdir(parents=True, exist_ok=True)
            settings.write_text(json.dumps(data), encoding='utf-8')
            results.append((True, f'Told Lastbook to use it ({settings})'))
        return True, results
    except OSError as e:
        return False, results + [(False, f'Could not create the library in {folder}: {e}')]


def cache_dir():
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA', str(Path.home()))) / 'lastbook-maps'
    if sys.platform == 'darwin':
        return Path.home() / 'Library' / 'Caches' / 'lastbook-maps'
    return Path(os.environ.get('XDG_CACHE_HOME') or Path.home() / '.cache') / 'lastbook-maps'


class Lib:
    """The files this tool keeps in a library."""

    def __init__(self, library):
        self.root = Path(library)
        self.geo = self.root / 'derived' / 'geo'
        self.national = self.geo / 'national.sqlite'
        self.backup = self.geo / 'national.sqlite.before-eu'
        self.registry = self.geo / 'geofabrik-maps.json'
        self.regions = self.geo / 'regions'
        self.places = self.geo / 'places.sqlite'

    def load(self):
        try:
            data = json.loads(self.registry.read_text(encoding='utf-8'))
            return data if isinstance(data.get('maps'), dict) else {'version': 1, 'maps': {}}
        except (OSError, ValueError, AttributeError):
            return {'version': 1, 'maps': {}}

    def save(self, data):
        self.geo.mkdir(parents=True, exist_ok=True)
        tmp = self.registry.with_name(self.registry.name + '.part')
        tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, self.registry)

    def region_file(self, key, new=False):
        return self.regions / (safe(key) + ('.new' if new else '.sqlite'))


def label_of(name):
    return f'OpenStreetMap ({name})'


def unpack(blob):
    a = array('i')
    a.frombytes(blob)
    parts, i = [], 1
    for _ in range(a[0]):
        n = a[i]
        i += 1
        x = y = 0
        pts = []
        for _ in range(n):
            x += a[i]
            y += a[i + 1]
            i += 2
            pts.append((x / 1e6, y / 1e6))
        parts.append(pts)
    return parts


def ro(path):
    return sqlite3.connect('file:%s?mode=ro' % Path(path).as_posix(), uri=True)


# ------------------------------------------------------------------------------------------------------------------ checks
def check_db(path, name, expect_places=True):
    """Checks on a map database (one region's or the merged one). Returns [(ok, text)]."""
    results = []
    try:
        if not os.path.getsize(path):
            return [(False, f'{name}: the file is empty')]
        db = ro(path)
    except (OSError, sqlite3.Error) as e:
        return [(False, f'{name}: cannot be opened ({e})')]
    try:
        quick = db.execute('PRAGMA quick_check').fetchone()[0]
        results.append((quick == 'ok', f'{name}: passes the SQLite integrity check' if quick == 'ok' else f'{name}: integrity check failed ({quick})'))
        tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        need = {'feat', 'poi', 'meta'}
        if not need <= tables:
            return results + [(False, f'{name}: missing tables {sorted(need - tables)}')]
        count = lambda sql, *a: db.execute(sql, a).fetchone()[0]
        roads, places, water, pins = (count('SELECT count(*) FROM feat WHERE layer = ?', 'road'), count('SELECT count(*) FROM feat WHERE layer = ?', 'place'),
                                      count('SELECT count(*) FROM feat WHERE layer = ?', 'water'), count('SELECT count(*) FROM poi'))
        islands, land = count('SELECT count(*) FROM feat WHERE layer = ?', 'island'), count('SELECT count(*) FROM feat WHERE layer = ?', 'land')
        results.append((roads > 0, f'{name}: {roads:,} roads, {places:,} place names, {water:,} water shapes, {land:,} land-use areas, {islands:,} islands, {pins:,} help points'
                                   + ('' if roads > 0 else ' (no roads: wrong or empty extract)')))
        row = db.execute("SELECT f.geom, i.minx, i.maxx, i.miny, i.maxy FROM feat f JOIN feat_idx i ON i.id = f.id WHERE f.layer = 'road' LIMIT 1").fetchone()
        if row:
            parts = unpack(row[0])
            inside = all(row[1] - 1e-4 <= x <= row[2] + 1e-4 and row[3] - 1e-4 <= y <= row[4] + 1e-4 for p in parts for x, y in p)
            results.append((bool(parts) and len(parts[0]) >= 2 and inside, f'{name}: a sample road shape decodes to coordinates inside its own bounds'))
    except sqlite3.Error as e:
        results.append((False, f'{name}: the file is damaged ({e})'))
    finally:
        db.close()
    return results


def counts(path):
    db = ro(path)
    try:
        return db.execute('SELECT count(*) FROM feat').fetchone()[0], db.execute('SELECT count(*) FROM poi').fetchone()[0]
    finally:
        db.close()


def merge(files, out, report=lambda text, fraction: None):
    """Region databases into one map database. Ids are shifted so they stay unique; the R-tree rows go with them."""
    out = Path(out)
    tmp = out.with_name(out.name + '.part')
    tmp.unlink(missing_ok=True)
    db = sqlite3.connect(tmp)
    db.executescript('PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;' + SCHEMA)
    names = []
    for n, f in enumerate(files):
        report('Merging the regions into one map', n / max(1, len(files)))
        fo = db.execute('SELECT coalesce(max(id), 0) FROM feat').fetchone()[0]
        po = db.execute('SELECT coalesce(max(id), 0) FROM poi').fetchone()[0]
        db.execute('ATTACH DATABASE ? AS r', (str(f),))
        db.execute('INSERT INTO feat SELECT id + ?, layer, cls, name, minz, geom FROM r.feat', (fo,))
        db.execute('INSERT INTO feat_idx SELECT id + ?, minx, maxx, miny, maxy, minz, maxz FROM r.feat_idx', (fo,))
        db.execute('INSERT INTO poi SELECT id + ?, cls, name, lon, lat FROM r.poi', (po,))
        names.append(db.execute("SELECT value FROM r.meta WHERE key = 'region'").fetchone()[0])
        db.commit()
        db.execute('DETACH DATABASE r')
    db.execute('CREATE INDEX poi_cls ON poi(cls, lon, lat)')
    db.executemany('INSERT INTO meta VALUES (?,?)', [('source', 'OpenStreetMap contributors (ODbL 1.0), regions: ' + ', '.join(names)),
                                                    ('region', ', '.join(names)), ('built', time.strftime('%Y-%m-%dT%H:%M:%S')), ('built_by', APP_NAME + ' ' + VERSION)])
    db.commit()
    db.close()
    os.replace(tmp, out)


def ensure_empty_map(geo):
    """server.py draws no tile unless map.sqlite exists (the detailed Southern California map); state maps ship it empty."""
    path = geo / 'map.sqlite'
    if not path.exists():
        db = sqlite3.connect(path)
        db.executescript(SCHEMA)
        db.commit()
        db.close()


# --------------------------------------------------------------------------------------------------------- Lastbook search
def update_places(lib, label, region_db=None):
    """Make a region's names searchable in Lastbook ("Find a town, ZIP or place"): replace its rows in derived/geo/places.sqlite.
    region_db None removes the rows. Returns [(ok, text)]."""
    lib.geo.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(lib.places)
    try:
        db.executescript("CREATE TABLE IF NOT EXISTS place(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, detail TEXT, lat REAL, lon REAL, rank INTEGER, source TEXT);"
                         "CREATE VIRTUAL TABLE IF NOT EXISTS place_fts USING fts5(name, detail, content='place', content_rowid='id', tokenize='unicode61');")
        old = db.execute('SELECT id, name, detail FROM place WHERE source = ?', (label,)).fetchall()
        for i, name, detail in old:
            db.execute("INSERT INTO place_fts(place_fts, rowid, name, detail) VALUES ('delete', ?, ?, ?)", (i, name, detail))
        db.execute('DELETE FROM place WHERE source = ?', (label,))
        added, sample = 0, None
        if region_db:
            db.execute('ATTACH DATABASE ? AS r', (str(region_db),))
            db.execute('INSERT INTO place(name, kind, detail, lat, lon, rank, source) SELECT name, kind, detail, lat, lon, rank, ? FROM r.placeidx', (label,))
            db.execute("INSERT INTO place_fts(rowid, name, detail) SELECT id, name, detail FROM place WHERE source = ?", (label,))
            added = db.execute('SELECT count(*) FROM place WHERE source = ?', (label,)).fetchone()[0]
            expected = db.execute('SELECT count(*) FROM r.placeidx').fetchone()[0]
            sample = db.execute('SELECT name FROM place WHERE source = ? AND rank = 1 ORDER BY id LIMIT 1', (label,)).fetchone() or \
                db.execute('SELECT name FROM place WHERE source = ? ORDER BY id LIMIT 1', (label,)).fetchone()
            db.commit()
            db.execute('DETACH DATABASE r')
        else:
            db.commit()
            expected = 0
        results = []
        if region_db:
            results.append((added == expected, f'{label}: {added:,} names added to Lastbook\'s search' if added == expected else f'{label}: {added} of {expected} names added'))
            if sample:
                token = ''.join(c for c in sample[0].split()[0] if c.isalnum())
                hit = db.execute('SELECT count(*) FROM place_fts f JOIN place p ON p.id = f.rowid WHERE place_fts MATCH ? AND p.source = ?',
                                 ('"%s"*' % token, label)).fetchone()[0] if token else 1
                results.append((hit > 0, f'{label}: searching for "{sample[0]}" finds it' if hit > 0 else f'{label}: the name "{sample[0]}" is not found by the search'))
        return results
    except sqlite3.Error as e:
        return [(False, f'{label}: Lastbook\'s search could not be updated ({e})')]
    finally:
        db.close()


# ------------------------------------------------------------------------------------------------------------------ download
def md5_of(path, cancel=None):
    h = hashlib.md5()
    with open(path, 'rb') as f:
        while block := f.read(1 << 22):
            h.update(block)
            if cancel and cancel():
                raise Cancelled()
    return h.hexdigest()


def remote_md5(url):
    """Geofabrik's published MD5 of an extract, or None."""
    try:
        with fetch(url + '.md5', timeout=30) as r:
            return r.read().decode('ascii', 'replace').split()[0].lower()
    except (OSError, IndexError):
        return None


def remote_size(url):
    try:
        with fetch(url, timeout=20, method='HEAD') as r:
            return int(r.headers.get('Content-Length') or 0)
    except (OSError, ValueError):
        return 0


def curl_download(url, tmp, report, cancel, total):
    exe = shutil.which('curl')
    cmd = [exe, '-sS', '-L', '--fail', '-A', HEADERS['User-Agent'], '-o', str(tmp), url]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=_no_console())
    while proc.poll() is None:
        time.sleep(0.4)
        have = tmp.stat().st_size if tmp.exists() else 0
        report(f'Downloading {have / 1e6:,.0f} of {total / 1e6:,.0f} MB (system curl)' if total else f'Downloading {have / 1e6:,.0f} MB (system curl)', have / total if total else 0.0)
        if cancel and cancel():
            proc.terminate()
            proc.wait()
            raise Cancelled()
    err = (proc.stderr.read() or b'').decode('utf-8', 'replace').strip()
    if proc.returncode != 0:
        raise OSError(err or f'curl exited with {proc.returncode}')


def download(url, dest, report, cancel):
    """Fetch an extract and check it against Geofabrik's MD5. Returns (path, md5)."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    expected = remote_md5(url)
    if dest.exists():
        report('Checking the file already downloaded', 0.0)
        have = md5_of(dest, cancel)
        if expected is None or have == expected:
            return dest, have
        dest.unlink()
    tmp = dest.with_name(dest.name + '.part')
    try:
        try:
            r = fetch(url, timeout=60, allow_curl=False)
        except OSError as e:
            if not (is_cert_error(e) and shutil.which('curl')):
                raise OSError(f'{e}. {tls_advice()}' if is_cert_error(e) else e)
            r = None                    # Python cannot verify the certificate: the system curl downloads it instead
            report('Python cannot verify the certificate: downloading with the system curl', 0.0)
            curl_download(url, tmp, report, cancel, remote_size(url))
        if r is not None:
            with r, open(tmp, 'wb') as f:
                total, done = int(r.headers.get('Content-Length') or 0), 0
                while block := r.read(1 << 20):
                    f.write(block)
                    done += len(block)
                    if cancel and cancel():
                        raise Cancelled()
                    report(f'Downloading {done / 1e6:,.0f} of {total / 1e6:,.0f} MB' if total else f'Downloading {done / 1e6:,.0f} MB', done / total if total else 0.0)
    except Cancelled:
        tmp.unlink(missing_ok=True)
        raise
    except OSError as e:
        tmp.unlink(missing_ok=True)
        raise RuntimeError(f'Download failed: {e}. If it says 404, download the file from {url} in your browser and choose it with "Use my own file".')
    report('Checking the download', 1.0)
    got = md5_of(tmp, cancel)
    if expected is not None and got != expected:
        tmp.unlink(missing_ok=True)
        raise RuntimeError("The download does not match Geofabrik's checksum (damaged in transit). Try again.")
    os.replace(tmp, dest)
    return dest, got


def free_gb(folder):
    p = Path(folder)
    while not p.exists():
        p = p.parent
    return shutil.disk_usage(p).free / 1e9


# ------------------------------------------------------------------------------------------------------------------ operations
def _swap_in(lib, files, report):
    """Merge, check and put the merged map in place. Returns [(ok, text)]; nothing is replaced unless every check passes."""
    lib.geo.mkdir(parents=True, exist_ok=True)
    staged = lib.geo / 'national.sqlite.new'
    merge(files, staged, report)
    want = [counts(f) for f in files]
    results = check_db(staged, 'The merged map')
    got = counts(staged)
    total = (sum(w[0] for w in want), sum(w[1] for w in want))
    results.append((got == total, f'The merged map holds exactly the regions\' shapes and points ({got[0]:,} and {got[1]:,})' if got == total
                    else f'The merged map has {got} but the regions have {total}'))
    if not all(ok for ok, _ in results):
        staged.unlink(missing_ok=True)
        return False, results
    if lib.national.exists() and not lib.backup.exists():
        shutil.copy2(lib.national, lib.backup)
    os.replace(staged, lib.national)
    ensure_empty_map(lib.geo)
    (lib.geo / 'national-status.json').unlink(missing_ok=True)       # the app's note and tile cache for the old map
    shutil.rmtree(lib.geo / 'tilecache', ignore_errors=True)
    final = check_db(lib.national, 'The installed map')
    if not all(ok for ok, _ in final):
        if lib.backup.exists():
            shutil.copy2(lib.backup, lib.national)
        return False, results + final + [(False, 'The check of the installed file failed, so the previous map was put back.')]
    return True, results + final


def install(keys, catalog, library, cache, buildings=None, streets=None, own=None, log=print, report=lambda text, fraction: None, cancel=None):
    """Install or update regions. buildings and streets None mean: as that region was installed before (an update keeps its choices).
    Returns (ok, [(ok, text)]). The library's map is replaced only if every check passes."""
    own = own or {}
    lib = Lib(library)
    if not is_library(library):
        return False, [(False, f'{library} is not a Lastbook library (no library-data/catalog.json). Open Lastbook once so setup can download a library, or choose the folder.')]
    unknown = [k for k in keys if k not in catalog or catalog[k].get('virtual')]
    if unknown:
        return False, [(False, f'Not a region on offer: {", ".join(unknown)}')]
    registry = lib.load()
    final_keys = sorted(set(registry['maps']) | set(keys))
    clash = overlaps(final_keys, catalog, registry['maps'])
    if clash:
        return False, [(False, f'{catalog.get(a, {"name": a})["name"]} contains {catalog.get(b, {"name": b})["name"]}: installing both would draw the same data twice. Remove one.') for a, b in clash]
    if free_gb(lib.geo) < 1.0 or free_gb(cache) < 0.5:
        return False, [(False, 'Less than 1 GB of free disk space: free some space first.')]
    lib.regions.mkdir(parents=True, exist_ok=True)
    n = len(keys)
    new = {}
    try:
        for k, key in enumerate(keys):
            region = catalog[key]
            name = region['name']
            weight = lambda f, k=k: (k + f) / n
            if key in own:
                log(f'{name}: using {own[key]}')
                path, md5 = Path(own[key]), md5_of(own[key], cancel)
            else:
                log(f'{name}: downloading {region["url"]}')
                path, md5 = download(region['url'], Path(cache) / (safe(key) + '-latest.osm.pbf'), lambda t, f, name=name, w=weight: report(f'{name}: {t}', 0.30 * w(f)), cancel)
            log(f'{name}: building (plain Python: the slow part)')
            dbfile = lib.region_file(key, new=True)
            old = registry['maps'].get(key, {})
            b = bool(old.get('buildings')) if buildings is None else buildings
            st = bool(old.get('streets', True)) if streets is None else streets          # street names are searchable unless you opt out
            stats = build_region_db(path, dbfile, name, b, st, lambda t, f, name=name, w=weight: report(f'{name}: {t}', 0.30 + 0.55 * w(f)), cancel)
            log(f'{name}: {stats["features"]:,} shapes, {stats["pins"]:,} help points, {stats["places"]:,} searchable names')
            checks = check_db(dbfile, name)
            if not all(ok for ok, _ in checks):
                for f in new.values():
                    f['file'].unlink(missing_ok=True)
                dbfile.unlink(missing_ok=True)
                return False, checks + [(False, 'Nothing was changed in your library.')]
            new[key] = {'file': dbfile, 'md5': md5, 'stats': stats, 'name': name, 'url': region['url'], 'buildings': b, 'streets': st}
        report('Merging', 0.88)
        files = [new[k]['file'] if k in new else lib.region_file(k) for k in final_keys]
        ok, checks = _swap_in(lib, files, lambda t, f: report(t, 0.88 + 0.06 * f))
        if not ok:
            for v in new.values():
                v['file'].unlink(missing_ok=True)
            return False, checks + [(False, 'The previous map was kept.')]
        for key, v in new.items():
            os.replace(v['file'], lib.region_file(key))
            registry['maps'][key] = {'name': v['name'], 'url': v['url'], 'md5': v['md5'], 'built': time.strftime('%Y-%m-%dT%H:%M:%S'),
                                     'features': v['stats']['features'], 'pins': v['stats']['pins'], 'places': v['stats']['places'],
                                     'streets': v['streets'], 'buildings': v['buildings'], 'label': label_of(v['name']), 'ancestors': ancestors(catalog, key), 'format': FORMAT}
        lib.save(registry)
        report('Adding the names to Lastbook\'s search', 0.95)
        for key in new:
            checks += update_places(lib, registry['maps'][key]['label'], lib.region_file(key))
        report('Done', 1.0)
        return all(ok for ok, _ in checks), checks + [(True, f'Installed in {lib.national}')]
    except Cancelled:
        for v in new.values():
            v['file'].unlink(missing_ok=True)
        (lib.geo / 'national.sqlite.new').unlink(missing_ok=True)
        return False, [(False, 'Cancelled. Nothing was changed in your library.')]
    except (RuntimeError, ValueError, OSError, sqlite3.Error) as e:
        for v in new.values():
            v['file'].unlink(missing_ok=True)
        (lib.geo / 'national.sqlite.new').unlink(missing_ok=True)
        return False, [(False, f'{e}  Nothing was changed in your library.')]


def remove(keys, library, log=print):
    """Remove regions. The map is rebuilt from the ones left; with none left, the map that was there before comes back."""
    lib = Lib(library)
    registry = lib.load()
    gone = [k for k in keys if k in registry['maps']]
    if not gone:
        return False, [(False, 'None of those is installed.')]
    left = sorted(set(registry['maps']) - set(gone))
    results = []
    try:
        if left:
            ok, results = _swap_in(lib, [lib.region_file(k) for k in left], lambda t, f: None)
            if not ok:
                return False, results + [(False, 'Nothing was removed.')]
        elif lib.backup.exists():
            shutil.copy2(lib.backup, lib.national)
            (lib.geo / 'national-status.json').unlink(missing_ok=True)
            shutil.rmtree(lib.geo / 'tilecache', ignore_errors=True)
            results.append((True, 'The map that was in the library before is back.'))
        else:
            lib.national.unlink(missing_ok=True)
            results.append((True, 'No earlier map was kept, so the library has no detailed map now.'))
        for k in gone:
            results += [r for r in update_places(lib, registry['maps'][k]['label'], None)]
            results.append((True, f'{registry["maps"][k]["name"]} removed (map and search names)'))
            lib.region_file(k).unlink(missing_ok=True)
            del registry['maps'][k]
        lib.save(registry)
        return all(ok for ok, _ in results), results
    except (OSError, sqlite3.Error) as e:
        return False, results + [(False, str(e))]


def restore(library):
    """Remove every region installed by this tool and put the earlier map back."""
    lib = Lib(library)
    keys = list(lib.load()['maps'])
    if keys:
        return remove(keys, library)
    if lib.backup.exists():
        shutil.copy2(lib.backup, lib.national)
        return True, [(True, 'The earlier map is back.')]
    return False, [(False, 'There is no earlier map to put back.')]


def migrate_registry(library, catalog):
    """Older versions stored regions under keys made from the URL ('europe/greece/greece'); the list now uses Geofabrik's ids ('greece').
    Rename them by matching the extract's URL (or, failing that, a unique name), and keep the region files in step. Also fills in the
    ancestors used to refuse overlapping regions. Returns [(old key, new key)]."""
    lib = Lib(library)
    reg = lib.load()
    by_url = {r['url']: k for k, r in catalog.items() if r.get('url')}
    moved, changed = [], False
    for old in list(reg['maps']):
        info = reg['maps'][old]
        if old in catalog:
            anc = ancestors(catalog, old)
            if info.get('ancestors') != anc:
                info['ancestors'] = anc
                changed = True
            continue
        new = by_url.get(info.get('url'))
        if not new:
            names = [k for k, r in catalog.items() if r['name'] == info.get('name') and not r.get('virtual')]
            new = names[0] if len(names) == 1 else None
        if new and new not in reg['maps']:
            src, dst = lib.region_file(old), lib.region_file(new)
            if src.exists() and not dst.exists():
                os.replace(src, dst)
            reg['maps'][new] = {**info, 'url': catalog[new]['url'], 'ancestors': ancestors(catalog, new)}
            del reg['maps'][old]
            moved.append((old, new))
            changed = True
    if changed:
        lib.save(reg)
    return moved


def check_updates(library, catalog=None, log=print):
    """{key: 'current' | 'newer' | 'unknown'} by comparing the stored MD5 with Geofabrik's current one."""
    out = {}
    for key, info in Lib(library).load()['maps'].items():
        url = info.get('url') or (catalog or {}).get(key, {}).get('url')
        latest = remote_md5(url) if url else None
        out[key] = 'unknown' if latest is None else ('current' if latest == info.get('md5') else 'newer')
        if out[key] in ('current', 'unknown') and info.get('format', 1) < FORMAT:
            out[key] = 'rebuild'            # same data, but this tool now makes more from it
    return out


# ------------------------------------------------------------------------------------------------------------------ self-test
def _v(n):
    out = bytearray()
    while True:
        b = n & 127
        n >>= 7
        if n:
            out.append(b | 128)
        else:
            out.append(b)
            return bytes(out)


def _zz(n):
    return (n << 1) if n >= 0 else ((-n) << 1) - 1


def _ld(field, data):
    return _v(field << 3 | 2) + _v(len(data)) + data


def _vi(field, n):
    return _v(field << 3) + _v(n)


def _packed(field, values):
    return _ld(field, b''.join(_v(x) for x in values))


def write_pbf(path, nodes, ways, bbox):
    """A small .osm.pbf for the self-test: nodes [(id, lat, lon, tags)], ways [(id, refs, tags)]."""
    def blob(kind, data):
        body = _vi(2, len(data)) + _ld(3, zlib.compress(data))
        header = _ld(1, kind) + _vi(3, len(body))
        return struct.pack('>I', len(header)) + header + body
    w, s, e, n = bbox
    head = _ld(1, _vi(1, _zz(round(w * 1e9))) + _vi(2, _zz(round(e * 1e9))) + _vi(3, _zz(round(n * 1e9))) + _vi(4, _zz(round(s * 1e9)))) \
        + _ld(4, b'OsmSchema-V0.6') + _ld(4, b'DenseNodes') + _ld(16, b'LastBook Map Downloader self-test')
    strings = ['']
    index = {'': 0}

    def sid(text):
        if text not in index:
            index[text] = len(strings)
            strings.append(text)
        return index[text]
    ids, lats, lons, kv = [], [], [], []
    pi = pla = plo = 0
    for nid, lat, lon, tags in nodes:
        ids.append(_zz(nid - pi))
        pi = nid
        la, lo = round(lat * 1e7), round(lon * 1e7)
        lats.append(_zz(la - pla))
        lons.append(_zz(lo - plo))
        pla, plo = la, lo
        for k, val in (tags or {}).items():
            kv += [sid(k), sid(val)]
        kv.append(0)
    dense = _packed(1, ids) + _packed(8, lats) + _packed(9, lons) + _packed(10, kv)
    way_msgs = []
    for wid, refs, tags in ways:
        keys, vals = [sid(k) for k in tags], [sid(v) for v in tags.values()]
        prev, deltas_ = 0, []
        for r in refs:
            deltas_.append(_zz(r - prev))
            prev = r
        way_msgs.append(_ld(3, _vi(1, wid) + _packed(2, keys) + _packed(3, vals) + _packed(8, deltas_)))
    groups = _ld(2, _ld(2, dense)) + _ld(2, b''.join(way_msgs))
    table = b''.join(_ld(1, t.encode('utf-8')) for t in strings)
    block = _ld(1, table) + groups
    with open(path, 'wb') as f:
        f.write(blob(b'OSMHeader', head) + blob(b'OSMData', block))


def test_extract(path, place='Αθήνα', lat0=40.0, lon0=20.0, roads=60, extra=0):
    nodes = [(1, lat0, lon0, {'place': 'city', 'name': place, 'population': '500000', 'name:en': 'Testville'}),
             (2, lat0 + .01, lon0 + .01, {'amenity': 'hospital', 'name': 'Νοσοκομείο ' + place})]
    ways, nid = [], 10
    for r in range(roads + extra):
        refs = []
        for c in range(6):
            nid += 1
            nodes.append((nid, lat0 - .05 + r * .0005, lon0 - .05 + c * .01, None))
            refs.append(nid)
        ways.append((1000 + r, refs, {'highway': 'residential', 'name': f'Ερμού {r}'}))
    lake = []
    for dy, dx in ((.03, .03), (.03, .05), (.05, .05), (.05, .03)):
        nid += 1
        nodes.append((nid, lat0 + dy, lon0 + dx, None))
        lake.append(nid)
    ways.append((9000, lake + [lake[0]], {'natural': 'water', 'water': 'lake', 'name': 'Λίμνη'}))
    ring = []
    for dy, dx in ((.10, .10), (.10, .12), (.12, .12), (.12, .10)):          # counter-clockwise: an island
        nid += 1
        nodes.append((nid, lat0 + dy, lon0 + dx, None))
        ring.append(nid)
    ways.append((9001, ring + [ring[0]], {'natural': 'coastline'}))
    hole = []
    for dy, dx in ((.10, .14), (.12, .14), (.12, .16), (.10, .16)):          # clockwise: water inside land, not an island
        nid += 1
        nodes.append((nid, lat0 + dy, lon0 + dx, None))
        hole.append(nid)
    ways.append((9002, hole + [hole[0]], {'natural': 'coastline'}))
    write_pbf(path, nodes, ways, (lon0 - .2, lat0 - .2, lon0 + .2, lat0 + .2))


def selftest(report=lambda text: None, offline=False):
    """Checks that everything works on this computer. Returns [(ok, text)]: the first ✗ says what to fix."""
    import http.server
    import tempfile
    global BASE
    results = []

    def add(ok, text):
        results.append((bool(ok), text))
        report(('✓ ' if ok else '✗ ') + text)
        return ok
    add(sys.version_info >= (3, 9), f'Python {sys.version.split()[0]} (3.9 or later needed)')
    mem = sqlite3.connect(':memory:')
    for name, sql in (('R-tree (the map index)', 'CREATE VIRTUAL TABLE t USING rtree(id, a, b)'),
                      ('FTS5 (Lastbook\'s search)', "CREATE VIRTUAL TABLE f USING fts5(x, tokenize='unicode61')")):
        try:
            mem.execute(sql)
            add(True, f'SQLite {sqlite3.sqlite_version} has {name}')
        except sqlite3.Error as e:
            add(False, f'SQLite lacks {name}: {e}. This Python cannot build maps; install a Python from python.org.')
    mem.close()
    try:
        import tkinter  # noqa: F401
        add(True, 'tkinter (the window) is available')
    except ImportError:
        add(False, 'tkinter is missing: the window will not open (Linux: sudo apt install python3-tk). The command line still works.')
    add(('MIT License' in LICENSE_TEXT) and (donate_url() == '' or donate_url().startswith(('http://', 'https://'))), 'Licence text is present, and the donation link is either unset or a web address')
    # creating a library (in a temporary place; the real Lastbook settings are not touched)
    lt = Path(tempfile.mkdtemp(prefix='lastbook-selftest-lib-'))
    try:
        (lt / 'settings').mkdir()
        (lt / 'settings' / 'settings.json').write_text(json.dumps({'library': '/old', 'other': 7}))
        ok_a, _ = create_library(lt / 'LastbookData', remember=True, settings_dir=lt / 'settings')
        kept = json.loads((lt / 'settings' / 'settings.json').read_text())
        add(ok_a and is_library(lt / 'LastbookData') and kept.get('library') == str(lt / 'LastbookData') and kept.get('other') == 7,
            'An empty Lastbook library can be created and Lastbook told about it (other settings are kept)')
        (lt / 'LastbookData' / 'library-data' / 'catalog.json').write_text('[{"keep": 1}]')
        create_library(lt / 'LastbookData', remember=False)
        add((lt / 'LastbookData' / 'library-data' / 'catalog.json').read_text() == '[{"keep": 1}]', 'An existing library is never overwritten')
    finally:
        shutil.rmtree(lt, ignore_errors=True)
    old_base = BASE
    tmp = Path(tempfile.mkdtemp(prefix='lastbook-selftest-'))
    server = None
    try:
        www = tmp / 'www'
        (www / 'europe' / 'testland').mkdir(parents=True)

        class Quiet(http.server.SimpleHTTPRequestHandler):
            def __init__(self, *a, **k):
                super().__init__(*a, directory=str(www), **k)

            def log_message(self, *a):
                pass
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), Quiet)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        BASE = f'http://127.0.0.1:{server.server_address[1]}/'

        def publish(extra=0):
            test_extract(www / 'europe' / 'testland' / 'testland-latest.osm.pbf', extra=extra)
            (www / 'europe' / 'testland' / 'testland-latest.osm.pbf.md5').write_text(md5_of(www / 'europe' / 'testland' / 'testland-latest.osm.pbf') + '  testland-latest.osm.pbf\n')
        publish()
        index = {'type': 'FeatureCollection', 'features': [
            {'type': 'Feature', 'properties': {'id': 'europe', 'name': 'Europe', 'urls': {'pbf': BASE + 'europe/europe-latest.osm.pbf'}}},
            {'type': 'Feature', 'properties': {'id': 'testland', 'parent': 'europe', 'name': 'Testland<br />(the test region)', 'iso3166-1:alpha2': ['TL'],
                                               'urls': {'pbf': BASE + 'europe/testland/testland-latest.osm.pbf'}}}]}
        (www / 'index-v1-nogeom.json').write_text(json.dumps(index))
        (www / 'europe' / 'europe-latest.osm.pbf').write_bytes(b'')
        if shutil.which('curl'):
            try:
                body = curl_fetch(BASE + 'index-v1-nogeom.json').read()
                size = curl_fetch(BASE + 'index-v1-nogeom.json', method='HEAD').headers.get('content-length')
                add(json.loads(body)['features'] and size == str(len(body)), 'The system curl (used when Python cannot verify a certificate) can fetch and read headers')
            except (OSError, ValueError, KeyError) as e:
                add(False, f'The system curl fallback does not work: {e}')
        else:
            add(True, 'The system curl is not installed: if Python cannot verify a certificate there is no fallback')
        # 1. catalogue
        catalog, where = load_catalog(tmp / 'catalog.json')
        add('testland' in catalog and catalog['testland']['parent'] == 'europe' and catalog['testland']['name'] == 'Testland (the test region)',
            'The list of regions is read from id and parent (not from the URLs), and <br /> is cleaned out of names')
        # 2. install from a "server": download, MD5, build, merge, checks, search
        lib = tmp / 'lib'
        (lib / 'library-data').mkdir(parents=True)
        (lib / 'library-data' / 'catalog.json').write_text('[]')
        (lib / 'derived' / 'geo').mkdir(parents=True)
        (lib / 'derived' / 'geo' / 'national.sqlite').write_bytes(b'earlier map')
        db = sqlite3.connect(lib / 'derived' / 'geo' / 'places.sqlite')
        db.executescript("CREATE TABLE place(id INTEGER PRIMARY KEY, name TEXT, kind TEXT, detail TEXT, lat REAL, lon REAL, rank INTEGER, source TEXT);"
                         "CREATE VIRTUAL TABLE place_fts USING fts5(name, detail, content='place', content_rowid='id', tokenize='unicode61');"
                         "INSERT INTO place(name,kind,detail,lat,lon,rank,source) VALUES ('Springfield','town','Illinois',39.8,-89.6,3,'USGS GNIS');"
                         "INSERT INTO place_fts(place_fts) VALUES ('rebuild');")
        db.commit()
        db.close()
        ok, checks = install(['testland'], catalog, lib, tmp / 'cache', None, None, None, lambda t: None)
        add(ok, 'Download, MD5 check, build, merge and install' + ('' if ok else ': ' + '; '.join(t for g, t in checks if not g)))
        if ok:
            lb = Lib(lib)

            def find(q):
                d = sqlite3.connect(lb.places)
                try:
                    return d.execute('SELECT p.name, p.kind FROM place_fts f JOIN place p ON p.id = f.rowid WHERE place_fts MATCH ?', ('"%s"*' % q,)).fetchall()
                finally:
                    d.close()
            d = sqlite3.connect(lb.national)
            add(d.execute("SELECT count(*) FROM feat WHERE layer = 'island'").fetchone()[0] == 1, 'A closed coastline becomes an island, a clockwise one does not')
            add(d.execute("SELECT count(*) FROM feat WHERE layer = 'ocean'").fetchone()[0] == 1, 'Where every coastline closes, the sea around the islands is made too')
            d.close()
            add(bool(find('Testville')) and bool(find('Αθήνα')), 'Lastbook\'s search finds a town by its English and its Greek name')
            add(any(k == 'street' for n, k in find('Ερμού')), 'Street names are searchable (on by default)')
            add(find('Springfield'), 'The names that were already in Lastbook\'s search are still there')
            # 3. a newer extract
            add(check_updates(lib, catalog).get('testland') == 'current', 'An unchanged extract is reported as up to date')
            publish(extra=40)
            add(check_updates(lib, catalog).get('testland') == 'newer', 'A changed extract is reported as an update')
            ok2, c2 = install(['testland'], catalog, lib, tmp / 'cache', None, None, None, lambda t: None)
            add(ok2 and check_updates(lib, catalog).get('testland') == 'current', 'Updating rebuilds it, and it is then up to date')
            # 4. overlap, remove, restore
            add(not install(['europe'], catalog, lib, tmp / 'cache')[0], 'Europe is refused while a region inside it is installed (it would be drawn twice)')
            ok3, c3 = restore(lib)
            add(ok3 and (lib / 'derived' / 'geo' / 'national.sqlite').read_bytes() == b'earlier map' and not Lib(lib).load()['maps'],
                'Restore removes the regions and puts the earlier map back')
            add(find('Springfield') and not find('Testville'), 'Restore removes the region\'s names from search and keeps the others')
    except Exception as e:                       # the self-test must report, not crash
        add(False, f'The self-test stopped: {e!r}')
    finally:
        BASE = old_base
        if server:
            server.shutdown()
            server.server_close()
        shutil.rmtree(tmp, ignore_errors=True)
    if offline:
        return results
    # 5. the real Geofabrik
    report('Now the real Geofabrik (needs the internet)…')
    if BASE.startswith('https://'):
        try:
            with fetch(BASE + 'index-v1-nogeom.json', timeout=30, method='HEAD', allow_curl=False):
                add(True, 'Python can verify Geofabrik\'s certificate')
        except OSError as e:
            if is_cert_error(e):
                try:
                    curl_fetch(BASE + 'index-v1-nogeom.json', 30, 'HEAD')
                    add(True, 'Python cannot verify Geofabrik\'s certificate, but the system curl can: downloads will use curl automatically')
                except OSError as e2:
                    add(False, f'Neither Python nor curl can verify Geofabrik\'s certificate ({e2}). {tls_advice()}')
    catalog, where = load_catalog(Path(tempfile.gettempdir()) / 'lastbook-selftest-catalog.json')
    live = where.startswith('Geofabrik')
    tops = sorted(r['name'] for r in catalog.values() if r['parent'] is None) if live else []
    add(live, f'The live list of regions loads: {len(catalog)} regions' if live else f'The live list of regions did NOT load: {where}. Without it the window shows only the 27 EU countries.')
    if live:
        add(len(tops) >= 6 and 'Europe' in tops, 'Continents at the top: ' + ', '.join(tops))
        small = min((k for k in catalog if 'monaco' in k), default=None) or next(iter(catalog))
        md5 = remote_md5(catalog[small]['url'])
        add(md5 is not None, f'Geofabrik\'s checksum for {catalog[small]["name"]} can be fetched' if md5 else f'Geofabrik\'s checksum for {catalog[small]["name"]} could not be fetched: updates cannot be checked')
    return results


# ------------------------------------------------------------------------------------------------------------------ names
def resolve(catalog, token):
    """A region from what the person typed: its id (greece), a name (Greece), or an EU code (EU-GR)."""
    t = token.strip()
    if t in catalog and not catalog[t].get('virtual'):
        return t
    if t.upper().startswith('EU-') and EU_SLUG.get(t.upper()[3:]) in catalog:
        return EU_SLUG[t.upper()[3:]]
    hits = [k for k, r in catalog.items() if not r.get('virtual') and (r['name'].lower() == t.lower() or k.lower() == t.lower() or k.lower().endswith('/' + t.lower()))]
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(f'"{token}" is ambiguous: {", ".join(hits)}' if hits else f'"{token}" is not a region on offer (try: lastbook_map_downloader.py list {token})')


def matches(catalog, words):
    words = [w.lower() for w in words.split()]
    return sorted((k for k, r in catalog.items() if all(w in (k + ' ' + r['name'] + ' ' + ' '.join(r['iso'])).lower() for w in words)),
                  key=lambda k: trail(catalog, k).lower())


def status_text(info, update):
    if info is None:
        return ''
    return {'newer': 'Update available', 'rebuild': 'Rebuild for islands and coasts', 'current': 'Installed, up to date'}.get(update, 'Installed')


# ------------------------------------------------------------------------------------------------------------------ window
ALL = 'All continents'


def run_window():
    try:
        import tkinter as tk
        from tkinter import filedialog, messagebox, ttk
    except ImportError:
        sys.exit('The window needs tkinter, which comes with Python. On Linux: sudo apt install python3-tk\n'
                 'Or use it without a window: python3 lastbook_map_downloader.py list')

    class App:
        def __init__(self, root):
            self.root, self.q, self.cancel_flag, self.catalog, self.updates, self.own = root, queue.Queue(), False, {}, {}, {}
            self.checked, self.continent_key, self.live, self.offered = set(), {}, False, False
            root.title(APP_NAME)
            foot = ttk.Frame(root)
            foot.pack(side='bottom', fill='x', padx=10, pady=(2, 6))
            foot.columnconfigure(1, weight=1)
            ttk.Button(foot, text='About / Licences', command=self.show_about).grid(row=0, column=0, rowspan=2, sticky='w')
            ttk.Label(foot, text=f'{PUBLISHER} - {time.localtime().tm_year}', anchor='center', foreground='#555555').grid(row=0, column=1, sticky='ew')
            ttk.Label(foot, text='Map data \u00a9 OpenStreetMap contributors (ODbL)', anchor='center', foreground='#777777').grid(row=1, column=1, sticky='ew')
            ttk.Button(foot, text='\u2665 Donate', command=self.donate).grid(row=0, column=2, rowspan=2, sticky='e')
            pad = {'padx': 10, 'pady': 3}
            ttk.Label(root, text=APP_NAME, font=('TkDefaultFont', 16, 'bold')).pack(anchor='w', **pad)
            ttk.Label(root, text='OpenStreetMap maps for Lastbook: every region Geofabrik offers').pack(anchor='w', padx=10)
            self.intro = ttk.Label(root, text='Pick regions, install them, check for newer data. Close Lastbook first. Names also become searchable in Lastbook. '
                                   'No relief, and no address search.', wraplength=820, justify='left')
            self.intro.pack(anchor='w', **pad)
            lib = ttk.LabelFrame(root, text='Your Lastbook library')
            lib.pack(fill='x', **pad)
            self.library = tk.StringVar(value=str(find_library() or ''))
            ttk.Entry(lib, textvariable=self.library).pack(side='left', fill='x', expand=True, padx=6, pady=5)
            ttk.Button(lib, text='Browse…', command=self.browse_library).pack(side='left', padx=6)
            self.create_btn = ttk.Button(lib, text='Create library…', command=self.create_library)
            self.lib_status = ttk.Label(root, text='', wraplength=820, justify='left')
            self.lib_status.pack(anchor='w', padx=14)
            self.banner = ttk.Label(root, text='', wraplength=860, justify='left', foreground='#b42318')
            self.banner.pack(anchor='w', padx=14)

            bar = ttk.Frame(root)
            bar.pack(fill='x', **pad)
            ttk.Label(bar, text='Search regions:').pack(side='left')
            self.search = tk.StringVar()
            ttk.Entry(bar, textvariable=self.search, width=28).pack(side='left', padx=6)
            self.continent = tk.StringVar(value=ALL)
            self.continent_box = ttk.Combobox(bar, textvariable=self.continent, values=[ALL], state='readonly', width=18)
            self.continent_box.pack(side='left', padx=6)
            self.continent.trace_add('write', lambda *a: self.fill())
            self.only_installed = tk.BooleanVar(value=False)
            ttk.Checkbutton(bar, text='Only installed', variable=self.only_installed, command=self.fill).pack(side='left', padx=8)
            ttk.Button(bar, text='Refresh list', command=self.load_catalog).pack(side='right')
            self.source = ttk.Label(bar, text='')
            self.source.pack(side='right', padx=8)

            frame = ttk.Frame(root)
            frame.pack(fill='both', expand=True, **pad)
            self.tree = ttk.Treeview(frame, columns=('status', 'built'), selectmode='extended', height=5)
            self.tree.heading('#0', text='Region')
            self.tree.heading('status', text='Status')
            self.tree.heading('built', text='Built')
            self.tree.column('#0', width=380, stretch=True)
            self.tree.column('status', width=150, stretch=False)
            self.tree.column('built', width=90, stretch=False)
            sb = ttk.Scrollbar(frame, command=self.tree.yview)
            self.tree.configure(yscrollcommand=sb.set)
            sb.pack(side='right', fill='y')
            self.tree.pack(side='left', fill='both', expand=True)
            self.tree.bind('<Button-1>', self.on_click)
            self.tree.bind('<space>', lambda e: [self.toggle(i) for i in self.tree.selection()] and 'break')
            self.tree.tag_configure('installed', foreground='#1a7f37')
            self.tree.tag_configure('newer', foreground='#b54708')

            row = ttk.Frame(root)
            row.pack(fill='x', **pad)
            self.count = ttk.Label(row, text='Nothing ticked. Click a region to tick it.')
            self.count.pack(side='left')
            ttk.Button(row, text='Untick all', command=self.untick_all).pack(side='right')
            ttk.Button(row, text='Tick all shown', command=self.tick_shown).pack(side='right', padx=6)
            row = ttk.Frame(root)
            row.pack(fill='x', **pad)
            self.buildings = tk.BooleanVar(value=False)
            self.streets = tk.BooleanVar(value=True)
            ttk.Checkbutton(row, text='Draw buildings (much larger)', variable=self.buildings).pack(side='left')
            ttk.Checkbutton(row, text='Make street names searchable (larger)', variable=self.streets).pack(side='left', padx=12)
            self.own_label = ttk.Label(row, text='')
            ttk.Button(row, text='Use my own file…', command=self.pick_own).pack(side='right')
            self.selftest_btn = ttk.Button(row, text='Self-test', command=self.run_selftest)
            self.selftest_btn.pack(side='right', padx=6)
            self.own_label.pack(side='right', padx=6)

            row = ttk.Frame(root)
            row.pack(fill='x', **pad)
            self.buttons = {}
            for text, cmd in (('Install / update selected', self.install_selected), ('Remove selected', self.remove_selected),
                              ('Check for updates', self.check), ('Update all', self.update_all),
                              ('Restore previous map', self.restore)):
                b = ttk.Button(row, text=text, command=cmd)
                b.pack(side='left', padx=(0, 6))
                self.buttons[text] = b
            self.cancel_btn = ttk.Button(row, text='Cancel', command=self.cancel, state='disabled')
            self.cancel_btn.pack(side='left')
            ttk.Button(row, text='Quit', command=root.destroy).pack(side='right')

            self.bar = ttk.Progressbar(root, maximum=1000)
            self.bar.pack(fill='x', **pad)
            self.state = ttk.Label(root, text='Loading the list of regions…')
            self.state.pack(anchor='w', padx=14)
            f2 = ttk.Frame(root)
            f2.pack(fill='both', expand=True, **pad)
            self.text = tk.Text(f2, height=5, wrap='word', state='disabled')
            s2 = ttk.Scrollbar(f2, command=self.text.yview)
            self.text.configure(yscrollcommand=s2.set)
            s2.pack(side='right', fill='y')
            self.text.pack(side='left', fill='both', expand=True)
            self.text.tag_configure('ok', foreground='#1a7f37')
            self.text.tag_configure('bad', foreground='#b42318')
            self.search.trace_add('write', lambda *a: self.fill())
            self.library.trace_add('write', lambda *a: self.refresh_library())
            self.refresh_library()
            self.load_catalog()
            self.fit_window()
            root.after(100, self.poll)
            root.after(900, self.offer_library)

        # ---- helpers
        def fit_window(self):
            """Open at the size the contents need, but never bigger than the screen: the bottom row (About, Donate) must always be visible.
            Allows for the title bar and a taskbar, and puts the window near the top. The list and the log take up any slack, so a small
            screen only makes them shorter."""
            root = self.root
            root.update_idletasks()
            sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
            need_w, need_h = root.winfo_reqwidth(), root.winfo_reqheight()
            room_w, room_h = max(600, sw - 40), max(480, sh - 120)
            w = min(max(need_w + 24, 900), room_w)
            h = min(max(need_h + 24, 780), room_h)
            root.minsize(min(need_w, room_w), min(need_h, room_h))
            root.geometry(f'{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 6)}')
            root.bind('<Configure>', self.on_resize)

        def on_resize(self, event):
            if event.widget is self.root:
                wrap = max(320, event.width - 60)
                for label in (self.intro, self.lib_status, self.banner):
                    label.configure(wraplength=wrap)

        def say(self, text, tag=None):
            self.text.configure(state='normal')
            self.text.insert('end', text + '\n', tag)
            self.text.see('end')
            self.text.configure(state='disabled')

        def lib(self):
            return Path(self.library.get().strip())

        def registry(self):
            return Lib(self.lib()).load()['maps'] if is_library(self.lib()) else {}

        def migrate(self):
            if self.live and self.catalog and is_library(self.lib()):
                moved = migrate_registry(self.lib(), self.catalog)
                if moved:
                    self.say(f'Brought {len(moved)} installed region(s) up to the current list: ' + ', '.join(self.catalog[n]['name'] for o, n in moved) + '.')

        def refresh_library(self):
            self.migrate()
            if is_library(self.lib()):
                n = len(self.registry())
                self.lib_status.configure(text='✓ Library found.' + (f'  {n} region{"s" if n != 1 else ""} installed.' if n else ''), foreground='#1a7f37')
                self.create_btn.pack_forget()
            else:
                self.lib_status.configure(text='✗ No Lastbook library here. Choose the folder that holds library-data/catalog.json, or press "Create library…" '
                                               'to make an empty one (Lastbook\'s own setup offers only US state maps).', foreground='#b42318')
                if not self.create_btn.winfo_ismapped():
                    self.create_btn.pack(side='left', padx=(0, 6), pady=5)
            self.fill()

        def create_library(self, intro=''):
            """Make an empty Lastbook library and point Lastbook at it. Yes: the usual place; No: choose a folder; Cancel: do nothing."""
            where = default_library_folder()
            answer = messagebox.askyesnocancel('Create a Lastbook library', intro + (
                'Lastbook can only start from a "library". Its own setup offers only US state maps, so this program can create an empty library '
                'instead, and tell Lastbook to use it. The maps and the search come from this program.\n\n'
                f'Create it here?\n{where}\n\nYes = create it here    No = choose another folder    Cancel = not now'))
            if answer is None:
                return
            folder = where
            if answer is False:
                chosen = filedialog.askdirectory(title='Choose the folder in which to create LastbookData')
                if not chosen:
                    return
                folder = Path(chosen) / 'LastbookData'
            ok, results = create_library(folder)
            for good, line in results:
                self.say(('✓ ' if good else '✗ ') + line, 'ok' if good else 'bad')
            if ok:
                self.library.set(str(folder))
                messagebox.showinfo('Library created', 'Done. Lastbook will start from this library next time you open it. '
                                                       'Now tick a region and install it.')
            else:
                messagebox.showwarning('Could not create the library', results[-1][1])

        def offer_library(self):
            if not self.offered and not is_library(self.lib()):
                self.offered = True
                self.create_library('No Lastbook library was found on this computer.\n\n')

        def browse_library(self):
            folder = filedialog.askdirectory(title='Choose your Lastbook library folder')
            if folder:
                self.library.set(folder)

        def name_of(self, key):
            return self.catalog[key]['name'] if key in self.catalog else self.registry().get(key, {}).get('name', key)

        def label(self, key, flat):
            name = trail(self.catalog, key) if flat and key in self.catalog else self.name_of(key)
            return ('☑ ' if key in self.checked else '☐ ') + name

        def shown_keys(self):
            """Keys on show when the list is flat (searching, only installed, or one continent). Installed regions that the current list
            no longer has are still shown: they are on the disk."""
            reg = self.registry()
            q = self.search.get().strip()
            if self.only_installed.get():
                words = q.lower().split()
                keys = [k for k in reg if all(w in (k + ' ' + self.name_of(k)).lower() for w in words)]
                if self.continent.get() != ALL:
                    keys = [k for k in keys if k in self.catalog and top_of(self.catalog, k) == self.continent_key.get(self.continent.get())]
                return sorted(keys, key=lambda k: self.name_of(k).lower())
            keys = matches(self.catalog, q) if q else sorted(self.catalog, key=lambda k: trail(self.catalog, k).lower())
            if self.continent.get() != ALL:
                keys = [k for k in keys if top_of(self.catalog, k) == self.continent_key.get(self.continent.get())]
            return keys

        def fill(self):
            self.tree.delete(*self.tree.get_children())
            reg = self.registry()
            flat = bool(self.search.get().strip()) or self.only_installed.get()

            def values(key):
                info = reg.get(key)
                return (status_text(info, self.updates.get(key)), (info or {}).get('built', '')[:10])

            def tags(key):
                return ('newer',) if self.updates.get(key) in ('newer', 'rebuild') else (('installed',) if key in reg else ())
            if flat:
                for k in self.shown_keys():
                    self.tree.insert('', 'end', iid=k, text=self.label(k, True), values=values(k), tags=tags(k))
            else:
                children = {}
                for k, r in self.catalog.items():
                    children.setdefault(r['parent'], []).append(k)
                roots = sorted(children.get(None, []), key=lambda c: self.catalog[c]['name'])
                if self.continent.get() != ALL:
                    roots = [r for r in roots if r == self.continent_key.get(self.continent.get())]

                def add(parent, key):
                    self.tree.insert(parent, 'end', iid=key, text=self.label(key, False), values=values(key), tags=tags(key), open=bool(self.continent.get() != ALL and parent == ''))
                    for c in sorted(children.get(key, []), key=lambda c: self.catalog[c]['name']):
                        add(key, c)
                for k in roots:
                    add('', k)
            self.update_count()

        def on_click(self, event):
            if self.tree.identify_region(event.x, event.y) not in ('tree', 'cell'):
                return None
            row = self.tree.identify_row(event.y)
            if row and 'indicator' not in self.tree.identify_element(event.x, event.y):
                self.toggle(row)
            return None

        def toggle(self, key):
            if (key not in self.catalog and key not in self.registry()) or self.catalog.get(key, {}).get('virtual'):
                return True
            (self.checked.discard if key in self.checked else self.checked.add)(key)
            flat = bool(self.search.get().strip()) or self.only_installed.get()
            self.tree.item(key, text=self.label(key, flat))
            self.update_count()
            return True

        def tick_shown(self):
            """Tick the countries of the chosen continent, or the matches of a search, never a region together with one inside it."""
            searching = bool(self.search.get().strip()) or self.only_installed.get()
            if self.continent.get() != ALL and not searching:
                root = self.continent_key.get(self.continent.get())
                self.checked.update(k for k, r in self.catalog.items() if r['parent'] == root and not r.get('virtual'))
            elif searching or self.continent.get() != ALL:
                shown = self.shown_keys()
                inner = {a for k in shown for a in ancestors(self.catalog, k)}
                self.checked.update(k for k in shown if not self.catalog.get(k, {}).get('virtual') and k not in inner)
            else:
                messagebox.showinfo('Tick all shown', 'Pick a continent or type a search first: ticking every region at once is not what you want.')
            self.fill()

        def untick_all(self):
            self.checked.clear()
            self.fill()

        def update_count(self):
            n = len(self.checked)
            clash = overlaps(sorted(self.checked | set(self.registry())), self.catalog, self.registry())
            note = ''
            if clash:
                a, b = clash[0]
                note = f'   ⚠ {self.catalog.get(a, {"name": a})["name"]} contains {self.catalog.get(b, {"name": b})["name"]}: choose one of them.'
            self.count.configure(text=(f'{n} region{"s" if n != 1 else ""} ticked.' if n else 'Nothing ticked. Click a region to tick it.') + note,
                                 foreground='#b42318' if clash else '')

        def busy(self, on):
            for b in self.buttons.values():
                b.configure(state='disabled' if on else 'normal')
            self.cancel_btn.configure(state='normal' if on else 'disabled')

        def pick_own(self):
            sel = sorted(self.checked)
            if len(sel) != 1:
                messagebox.showinfo('Use my own file', 'Tick exactly one region first, then choose the .osm.pbf file for it.')
                return
            path = filedialog.askopenfilename(title='OpenStreetMap extract (.osm.pbf)', filetypes=[('OpenStreetMap extract', '*.pbf'), ('All files', '*')])
            if path:
                self.own = {sel[0]: path}
                self.own_label.configure(text=f'{self.catalog[sel[0]]["name"]}: {Path(path).name}')

        def ask(self, text):
            """Ask a yes/no question from a worker thread."""
            event, box = threading.Event(), [False]
            self.q.put(('ask', text, event, box))
            event.wait()
            return box[0]

        def launch(self, job, label):
            if not is_library(self.lib()):
                messagebox.showerror('No library', 'Choose your Lastbook library folder first.')
                return
            self.cancel_flag = False
            self.busy(True)
            self.say(label)

            def work():
                try:
                    ok, checks = job()
                except Exception as e:           # a bug must not leave the window stuck
                    ok, checks = False, [(False, f'Unexpected error: {e!r}')]
                self.q.put(('done', ok, checks))
            threading.Thread(target=work, daemon=True).start()

        # ---- actions
        def load_catalog(self):
            self.state.configure(text='Loading the list of regions…')

            def work():
                regions, where = load_catalog(cache_dir() / 'catalog.json')
                self.q.put(('catalog', regions, where))
            threading.Thread(target=work, daemon=True).start()

        def check(self):
            lib = self.lib()
            if not is_library(lib) or not self.registry():
                return
            self.state.configure(text='Checking for updates…')

            def work():
                self.q.put(('updates', check_updates(lib, self.catalog)))
            threading.Thread(target=work, daemon=True).start()

        def install_selected(self, keys=None, saved=False):
            keys = list(keys or sorted(self.checked))
            if not keys:
                messagebox.showinfo('Nothing chosen', 'Tick at least one region in the list.')
                return
            own, library = dict(self.own), self.lib()
            buildings, streets = (None, None) if saved else (self.buildings.get(), self.streets.get())

            def job():
                sizes = {k: remote_size(self.catalog[k]['url']) for k in keys if k not in own}
                total = sum(sizes.values())
                self.q.put(('log', f'Download size: {total / 1e9:.2f} GB for {len(keys)} region(s).'))
                if total > BIG_BYTES and not self.ask(
                        f'These downloads add up to {total / 1e9:.1f} GB. Reading that much in plain Python can take hours and many gigabytes of memory. Continue?'):
                    return False, [(False, 'Not started.')]
                return install(keys, self.catalog, library, cache_dir(), buildings, streets, own, lambda t: self.q.put(('log', t)),
                               lambda t, f: self.q.put(('progress', t, f)), lambda: self.cancel_flag)
            self.launch(job, 'Installing: ' + ', '.join(self.catalog[k]['name'] for k in keys))

        def update_all(self):
            keys = [k for k, v in self.updates.items() if v in ('newer', 'rebuild')]
            if not keys:
                messagebox.showinfo('Updates', 'Nothing newer is known. Press "Check for updates" first.')
                return
            self.install_selected(keys, saved=True)

        def remove_selected(self):
            keys = [k for k in sorted(self.checked) if k in self.registry()]
            if not keys:
                messagebox.showinfo('Remove', 'Tick installed regions to remove.')
                return
            if not messagebox.askyesno('Remove', 'Remove ' + ', '.join(self.catalog[k]['name'] if k in self.catalog else k for k in keys) + '? Their map and search names go.'):
                return
            library = self.lib()
            self.launch(lambda: remove(keys, library), 'Removing…')

        def restore(self):
            if not messagebox.askyesno('Put back the previous map', 'Remove ALL maps installed by this tool and put back the map the library had before?'):
                return
            library = self.lib()
            self.launch(lambda: restore(library), 'Putting back the previous map…')

        def donate(self):
            url = donate_url()
            if url:
                if not open_link(url):
                    messagebox.showinfo('Donate', f'Please open this address in your browser:\n\n{url}')
            else:
                messagebox.showinfo('Donate', 'Thank you for wanting to support this project.\n\nThe donation page has not been set up yet.\n\n'
                                              '(For the publisher: set DONATE_URL near the top of lastbook_map_downloader.py, or write the address '
                                              'on the first line of a file named donate_url.txt next to the program.)')

        def show_about(self):
            win = tk.Toplevel(self.root)
            win.title(f'About {APP_NAME}')
            win.geometry('720x520')
            win.transient(self.root)
            book = ttk.Notebook(win)
            book.pack(fill='both', expand=True, padx=8, pady=8)

            def page(title, text):
                frame = ttk.Frame(book)
                box = tk.Text(frame, wrap='word', padx=10, pady=8)
                bar = ttk.Scrollbar(frame, command=box.yview)
                box.configure(yscrollcommand=bar.set)
                bar.pack(side='right', fill='y')
                box.pack(side='left', fill='both', expand=True)
                box.insert('1.0', text)
                box.configure(state='disabled')
                book.add(frame, text=title)
            about = (f'{APP_NAME}\nVersion {VERSION}\n{PUBLISHER}\n\n'
                     'Adds OpenStreetMap maps of any region of the world to an installed Lastbook, and makes their place names searchable in Lastbook.\n\n'
                     f'{ATTRIBUTION}\n\n{DISCLAIMER}\n\nLicence: MIT (see the Licence tab). Full manual: USER_MANUAL.md.\n')
            page('About', about)
            page('Licence', read_text_file('LICENSE', LICENSE_TEXT))
            page('Third-party notices', read_text_file('THIRD_PARTY_NOTICES.md', NOTICES_SUMMARY))
            row = ttk.Frame(win)
            row.pack(fill='x', padx=8, pady=(0, 8))
            ttk.Button(row, text='OpenStreetMap copyright', command=lambda: open_link('https://www.openstreetmap.org/copyright')).pack(side='left')
            ttk.Button(row, text='\u2665 Donate', command=self.donate).pack(side='left', padx=6)
            ttk.Button(row, text='Close', command=win.destroy).pack(side='right')

        def run_selftest(self):
            self.selftest_btn.configure(state='disabled')
            self.say('Self-test: building a tiny map, installing it, searching it, updating and restoring it, then trying the real Geofabrik…')

            def work():
                try:
                    results = selftest(lambda t: self.q.put(('log', t)))
                except Exception as e:
                    results = [(False, f'The self-test crashed: {e!r}')]
                self.q.put(('selftest', results))
            threading.Thread(target=work, daemon=True).start()

        def cancel(self):
            self.cancel_flag = True
            self.state.configure(text='Cancelling…')

        def poll(self):
            try:
                while True:
                    item = self.q.get_nowait()
                    kind = item[0]
                    if kind == 'log':
                        self.say(item[1])
                    elif kind == 'progress':
                        self.state.configure(text=item[1])
                        self.bar['value'] = min(1.0, item[2]) * 1000
                    elif kind == 'catalog':
                        self.catalog = item[1]
                        tops = sorted((r['name'], k) for k, r in self.catalog.items() if r['parent'] is None)
                        self.continent_key = {n: k for n, k in tops}
                        self.continent_box.configure(values=[ALL] + [n for n, k in tops])
                        self.source.configure(text=f'{len(self.catalog)} regions')
                        live = self.live = item[2].startswith('Geofabrik')
                        self.migrate()
                        self.say(f'List of regions: {len(self.catalog)}, from {item[2]}.', None if live else 'bad')
                        self.banner.configure(text='' if live else f'⚠ Not the full list: {item[2]}. Press "Refresh list" to try again, or "Self-test" to see what is wrong.')
                        self.state.configure(text='Ready.')
                        self.fill()
                        self.check()
                    elif kind == 'updates':
                        self.updates = item[1]
                        news = [k for k, v in self.updates.items() if v in ('newer', 'rebuild')]
                        self.state.configure(text=f'{len(news)} installed region(s) have newer data.' if news else 'Everything installed is up to date.' if self.updates else 'Ready.')
                        self.fill()
                    elif kind == 'selftest':
                        self.selftest_btn.configure(state='normal')
                        bad = [t for g, t in item[1] if not g]
                        self.say('')
                        self.say(f'Self-test: {len(item[1]) - len(bad)} of {len(item[1])} checks passed.' + ('' if not bad else ' To fix: ' + bad[0]), 'ok' if not bad else 'bad')
                    elif kind == 'ask':
                        item[3][0] = messagebox.askyesno('Large download', item[1])
                        item[2].set()
                    else:
                        _, ok, checks = item
                        self.busy(False)
                        self.say('')
                        for good, line in checks:
                            self.say(('✓ ' if good else '✗ ') + line, 'ok' if good else 'bad')
                        self.state.configure(text='Done, and every check passed.' if ok else 'Not completed. See the list.')
                        self.bar['value'] = 1000 if ok else 0
                        self.own = {}
                        self.own_label.configure(text='')
                        if ok:
                            self.checked.clear()
                        self.updates = {k: v for k, v in self.updates.items() if v not in ('newer', 'rebuild') or not ok}
                        self.refresh_library()
                        (messagebox.showinfo if ok else messagebox.showwarning)('Done' if ok else 'Not completed',
                            'All checks passed. Open Lastbook: the map and the search have the new regions.' if ok else 'Something did not pass. Your library keeps what it had; see the list for why.')
            except queue.Empty:
                pass
            self.root.after(100, self.poll)

    if sys.platform == 'win32':
        try:
            import ctypes
            try:
                ctypes.windll.shcore.SetProcessDpiAwareness(1)
            except (AttributeError, OSError):
                ctypes.windll.user32.SetProcessDPIAware()
        except Exception:                      # a cosmetic improvement: never a reason not to start
            pass
    root = tk.Tk()
    App(root)
    root.mainloop()


# ------------------------------------------------------------------------------------------------------------------ command line
def print_checks(checks):
    for good, line in checks:
        print(('OK:     ' if good else 'FAILED: ') + line)


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):          # Greek names in a Windows console
        try:
            stream.reconfigure(errors='replace')
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=f'{APP_NAME} {VERSION} ({PUBLISHER}): OpenStreetMap maps for Lastbook. With no command, opens the window.')
    ap.add_argument('--version', action='version', version=f'{APP_NAME} {VERSION}')
    sub = ap.add_subparsers(dest='cmd')
    st = sub.add_parser('selftest', help='check that everything works on this computer')
    st.add_argument('--offline', action='store_true', help='skip the checks that need the internet')
    sub.add_parser('about', help='version, licence, attribution and the donation link')
    cl = sub.add_parser('create-library', help='make an empty Lastbook library, so Lastbook starts without its own setup')
    cl.add_argument('--path', help='the folder to create (default: the usual place, named LastbookData)')
    cl.add_argument('--no-remember', action='store_true', help='do not tell Lastbook to use it')
    ls = sub.add_parser('list', help='regions on offer')
    ls.add_argument('words', nargs='*')
    for name in ('installed', 'restore'):
        sub.add_parser(name).add_argument('--data')
    ins = sub.add_parser('install', help='install or update regions')
    ins.add_argument('regions', nargs='+', help='greece, Greece, EU-GR ...')
    ins.add_argument('--pbf', metavar='FILE', help='use this extract (only with one region)')
    ins.add_argument('--buildings', action='store_true')
    ins.add_argument('--no-streets', action='store_true', help='do not make street names searchable (they are by default)')
    upd = sub.add_parser('update', help='rebuild installed regions that have newer data')
    upd.add_argument('regions', nargs='*')
    rem = sub.add_parser('remove')
    rem.add_argument('regions', nargs='+')
    for p in (ins, upd, rem):
        p.add_argument('--data')
    a = ap.parse_args(argv)
    if a.cmd is None:
        return run_window()
    if a.cmd == 'about':
        print(f'{APP_NAME} {VERSION}\n{PUBLISHER}\n\n{ATTRIBUTION}\n\n{DISCLAIMER}\n\nLicence: MIT. See LICENSE and THIRD_PARTY_NOTICES.md.')
        print('Donate: ' + (donate_url() or '(not set up yet)'))
        return 0
    if a.cmd == 'create-library':
        ok, results = create_library(a.path, remember=not a.no_remember)
        print_checks(results)
        return 0 if ok else 1
    if a.cmd == 'selftest':
        results = selftest(print, offline=a.offline)
        bad = [t for g, t in results if not g]
        print(f'\n{len(results) - len(bad)} of {len(results)} checks passed.' + (f' To fix first: {bad[0]}' if bad else ''))
        return 1 if bad else 0
    catalog, where = load_catalog(cache_dir() / 'catalog.json', lambda t: print(t, file=sys.stderr))
    if a.cmd == 'list':
        for k in matches(catalog, ' '.join(a.words)):
            print(f'{k:<46} {trail(catalog, k)}')
        print(f'({len(catalog)} regions, from {where})', file=sys.stderr)
        return 0
    library = Path(a.data).expanduser() if getattr(a, 'data', None) else find_library()
    if not library or not is_library(library):
        sys.exit('Cannot tell where your library is. Pass --data FOLDER (the one holding library-data/catalog.json), or run:  lastbook_map_downloader.py create-library')
    if where.startswith('Geofabrik'):
        for old, new in migrate_registry(library, catalog):
            print(f'(installed region {old} is now listed as {new})', file=sys.stderr)
    last = ['']

    def report(text, fraction):
        if text != last[0]:
            last[0] = text
            print(f'[{fraction * 100:3.0f}%] {text}', flush=True)
    if a.cmd == 'installed':
        reg = Lib(library).load()['maps']
        status = check_updates(library, catalog)
        for k, v in sorted(reg.items()):
            print(f'{k:<46} {v["name"]:<20} built {v["built"][:10]}  {status_text(v, status.get(k))}')
        if not reg:
            print('Nothing installed by this tool.')
        return 0
    if a.cmd == 'restore':
        ok, checks = restore(library)
    elif a.cmd == 'remove':
        have = Lib(library).load()['maps']
        ok, checks = remove([t if t in have else resolve(catalog, t) for t in a.regions], library)
    elif a.cmd == 'update':
        keys = [resolve(catalog, t) for t in a.regions] or [k for k, v in check_updates(library, catalog).items() if v in ('newer', 'rebuild')]
        if not keys:
            print('Everything installed is up to date.')
            return 0
        ok, checks = install(keys, catalog, library, cache_dir(), None, None, None, print, report)
    else:
        keys = [resolve(catalog, t) for t in a.regions]
        own = {keys[0]: a.pbf} if a.pbf and len(keys) == 1 else {}
        ok, checks = install(keys, catalog, library, cache_dir(), a.buildings, False if a.no_streets else None, own, print, report)
    print_checks(checks)
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
