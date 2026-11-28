#!/usr/bin/env python3
"""Build a US XMLTV guide whose channel IDs match the IPTV provider's channel IDs.

Reads mapping.json ({provider_id: {"src": epgshare_channel_id, ...}}), downloads the free
EPG Share US guide files, and writes public/epg.xml and public/epg.xml.gz containing only
the mapped channels, relabelled with the provider's IDs, for a rolling window of time.

No credentials are used or stored. Standard library only."""
import gzip, io, json, os, re, sys, time, urllib.request, collections
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

BASE = "https://epgshare01.online/epgshare01/"
FILES = ["epg_ripper_US2.xml.gz", "epg_ripper_US_SPORTS1.xml.gz", "epg_ripper_US_LOCALS1.xml.gz"]
PAST_H, FUTURE_H, DESC_MAX = 6, 72, 200
UA = {"User-Agent": "Mozilla/5.0 (compatible; epg-remap/1.0)"}


def fetch(name, cache_dir):
    dest = os.path.join(cache_dir, name)
    if os.path.exists(dest) and time.time() - os.path.getmtime(dest) < 3600:
        return dest
    for attempt in range(4):
        try:
            req = urllib.request.Request(BASE + name, headers=UA)
            with urllib.request.urlopen(req, timeout=180) as r, open(dest, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b:
                        break
                    f.write(b)
            return dest
        except Exception as e:  # noqa
            print(f"download {name} failed ({e}); retry {attempt + 1}", file=sys.stderr)
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"could not download {name}")


def parse_ts(s):
    """XMLTV time 'YYYYmmddHHMMSS +ZZZZ' -> aware datetime."""
    m = re.match(r"(\d{14})\s*([+-]\d{4})?", s or "")
    if not m:
        return None
    dt = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
    tz = m.group(2) or "+0000"
    off = timedelta(hours=int(tz[1:3]), minutes=int(tz[3:5]))
    if tz[0] == "-":
        off = -off
    return dt.replace(tzinfo=timezone(off))


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    mapping = json.load(open(os.path.join(here, "mapping.json")))
    out_dir = os.path.join(here, "public")
    cache = os.environ.get("EPG_CACHE", os.path.join(here, ".cache"))
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(cache, exist_ok=True)

    # source id -> list of provider ids that want it
    want = collections.defaultdict(list)
    for pid, m in mapping.items():
        want[m["src"]].append(pid)

    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(hours=PAST_H), now + timedelta(hours=FUTURE_H)

    chan_xml = {}            # provider id -> <channel> xml
    prog_xml = []            # programme xml strings
    seen_src_with_progs = set()
    for name in FILES:
        path = fetch(name, cache)
        print("parsing", name, file=sys.stderr)
        with gzip.open(path, "rb") as fh:
            for ev, el in ET.iterparse(fh, events=("end",)):
                if el.tag == "channel":
                    sid = el.get("id")
                    if sid in want:
                        dn = next((d.text for d in el.findall("display-name") if d.text), sid)
                        for pid in want[sid]:
                            chan_xml.setdefault(
                                pid, f'<channel id="{escape(pid, {chr(34): "&quot;"})}">'
                                     f"<display-name>{escape(dn)}</display-name></channel>")
                    el.clear()
                elif el.tag == "programme":
                    sid = el.get("channel")
                    if sid in want:
                        st, en = parse_ts(el.get("start")), parse_ts(el.get("stop"))
                        if st and en and en > lo and st < hi:
                            title = (el.findtext("title") or "").strip()
                            sub = (el.findtext("sub-title") or "").strip()
                            desc = (el.findtext("desc") or "").strip()[:DESC_MAX]
                            body = f"<title>{escape(title)}</title>"
                            if sub:
                                body += f"<sub-title>{escape(sub)}</sub-title>"
                            if desc:
                                body += f"<desc>{escape(desc)}</desc>"
                            for pid in want[sid]:
                                prog_xml.append(
                                    f'<programme start="{el.get("start")}" stop="{el.get("stop")}" '
                                    f'channel="{escape(pid, {chr(34): "&quot;"})}">{body}</programme>')
                            seen_src_with_progs.add(sid)
                    el.clear()

    # keep only channels that actually have programmes
    have = {re.search(r'channel="([^"]*)"', p).group(1) for p in prog_xml}
    have = {h.replace("&quot;", '"') for h in have}
    channels = [x for pid, x in chan_xml.items() if pid in have]
    stamp = now.strftime("%Y%m%d%H%M%S +0000")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n'
           f'<tv generator-info-name="epg-remap" date="{stamp}">\n'
           + "\n".join(channels) + "\n" + "\n".join(prog_xml) + "\n</tv>\n")
    with open(os.path.join(out_dir, "epg.xml"), "w", encoding="utf-8") as f:
        f.write(xml)
    with gzip.open(os.path.join(out_dir, "epg.xml.gz"), "wb", compresslevel=9) as f:
        f.write(xml.encode("utf-8"))
    summary = {
        "built_utc": now.strftime("%Y-%m-%d %H:%M:%S"),
        "channels_in_mapping": len(mapping),
        "channels_with_listings": len(channels),
        "programmes": len(prog_xml),
        "window": f"-{PAST_H}h .. +{FUTURE_H}h",
    }
    json.dump(summary, open(os.path.join(out_dir, "status.json"), "w"), indent=1)
    with open(os.path.join(out_dir, "index.html"), "w") as f:
        f.write("<!doctype html><meta charset=utf-8><title>US guide</title>"
                "<h1>US guide</h1><ul><li><a href=epg.xml.gz>epg.xml.gz</a></li>"
                "<li><a href=epg.xml>epg.xml</a></li><li><a href=locals.xml.gz>locals.xml.gz</a></li><li><a href=status.json>status.json</a></li></ul>"
                f"<pre>{json.dumps(summary, indent=1)}</pre>")
    print(json.dumps(summary, indent=1))
    print("sizes: xml %.1f MB, gz %.1f MB" % (os.path.getsize(os.path.join(out_dir, "epg.xml")) / 1e6,
                                               os.path.getsize(os.path.join(out_dir, "epg.xml.gz")) / 1e6))


if __name__ == "__main__":
    main()
