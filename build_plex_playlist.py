#!/usr/bin/env python3
"""
build_plex_playlist.py - keeps your hand-picked Plex channels current.

BuddyChewChew/app-m3u-generator regenerates plex_us.m3u every day (fresh
stream links + the Plex access token + guide wiring). This script pulls that
file, keeps ONLY the channels listed in WANTED (matched by name), and writes
your own small playlist with the guide header (url-tvg) included.

Usage (Python 3, standard library only):
  python3 build_plex_playlist.py                  # writes ~/Desktop/plex_edit.m3u
  python3 build_plex_playlist.py --out /path.m3u
  python3 build_plex_playlist.py --install-cron   # also refresh every 6 hours
  python3 build_plex_playlist.py --serve 8089     # serve on your LAN, e.g.
        http://192.168.1.141:8089/plex_edit.m3u   (use as a Driftline source URL)
"""
import argparse, os, re, subprocess, sys, tempfile, urllib.request

SOURCE = "https://raw.githubusercontent.com/BuddyChewChew/app-m3u-generator/main/playlists/plex_us.m3u"
EPG = "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/master/Plex/us.xml.gz"

# Channel names exactly as they appear in the playlist (case-insensitive).
WANTED = [
    "Discovery Turbo TV",
    "The Emeril Lagasse Channel",
    "The First 48 by A&E",
]

def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "plex-edit/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read().decode("utf-8", "replace").splitlines()

def parse(lines):
    """Yield (tvg-name, [extra lines..., #EXTINF line, ..., url]) per channel."""
    i = 0
    while i < len(lines):
        if lines[i].startswith("#EXTINF"):
            block = [lines[i]]
            i += 1
            while i < len(lines) and not lines[i].startswith("#EXTINF"):
                if lines[i].strip():
                    block.append(lines[i])
                i += 1
            m = re.search(r'tvg-name="([^"]*)"', block[0])
            yield (m.group(1) if m else block[0].split(",", 1)[-1]).strip(), block
        else:
            i += 1

def build(out_path):
    src = fetch(SOURCE)
    channels = {n.casefold(): b for n, b in parse(src)}
    header = next((l for l in src if l.startswith("#EXTM3U")), "")
    m = re.search(r'url-tvg="([^"]*)"', header)
    epg = m.group(1) if m else EPG
    # github.com/.../raw/... redirects; the raw.githubusercontent form is direct
    epg = epg.replace("https://github.com/matthuisman/i.mjh.nz/raw/", "https://raw.githubusercontent.com/matthuisman/i.mjh.nz/")
    out = [f'#EXTM3U url-tvg="{epg}" x-tvg-url="{epg}"']
    missing = []
    for n, name in enumerate(WANTED, 1):
        block = channels.get(name.casefold())
        if not block:
            missing.append(name); continue
        info = re.sub(r'tvg-chno="[^"]*"', f'tvg-chno="{n}"', block[0], count=1)
        out += [info] + block[1:]
    if len(out) == 1:
        sys.exit("No channels found - keeping the existing playlist untouched.")
    out_path = os.path.expanduser(out_path)
    os.makedirs(os.path.dirname(out_path) or ".", exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out_path) or ".")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("\n".join(out) + "\n")
    os.replace(tmp, out_path)  # atomic: never leaves a half-written file
    print(f"Wrote {sum(l.startswith('#EXTINF') for l in out)} channels to {out_path}")
    if missing:
        print("Not in today's Plex list (skipped):", ", ".join(missing))

def install_cron(out_path):
    me = os.path.abspath(__file__)
    job = f"15 */6 * * * /usr/bin/python3 {me} --out {out_path} >/dev/null 2>&1"
    cur = subprocess.run(["crontab", "-l"], capture_output=True, text=True).stdout
    if me in cur:
        print("Cron job already installed."); return
    subprocess.run(["crontab", "-"], input=cur.rstrip("\n") + "\n" + job + "\n", text=True, check=True)
    print("Installed cron job: refresh every 6 hours.")

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="~/Desktop/plex_edit.m3u")
    ap.add_argument("--install-cron", action="store_true")
    ap.add_argument("--serve", type=int, metavar="PORT")
    a = ap.parse_args()
    build(a.out)
    if a.install_cron:
        install_cron(a.out)
    if a.serve:
        import functools, http.server
        d = os.path.dirname(os.path.expanduser(a.out))
        h = functools.partial(http.server.SimpleHTTPRequestHandler, directory=d)
        print(f"Serving {d} on port {a.serve} (Ctrl+C to stop)")
        http.server.ThreadingHTTPServer(("0.0.0.0", a.serve), h).serve_forever()
