#!/usr/bin/env python3
"""Build a small XMLTV file of US local-station listings, keyed by call sign.

Reads locals_wanted.txt (one call sign per line), streams the free EPG Share US locals guide, and writes
public/locals.xml.gz holding only those stations, with channel ids like 'WJLA.us', for a rolling window of time.
No credentials are used or stored. Standard library only."""
import gzip, os, re, sys, collections
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from xml.sax.saxutils import escape

from build_epg import fetch, parse_ts

FILE = "epg_ripper_US_LOCALS1.xml.gz"
PAST_H, FUTURE_H, DESC_MAX = 3, 48, 160


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    wanted = {l.strip().upper() for l in open(os.path.join(here, "locals_wanted.txt")) if l.strip() and not l.startswith("#")}
    out_dir = os.path.join(here, "public")
    cache = os.environ.get("EPG_CACHE", os.path.join(here, ".cache"))
    os.makedirs(out_dir, exist_ok=True)
    os.makedirs(cache, exist_ok=True)
    now = datetime.now(timezone.utc)
    lo, hi = now - timedelta(hours=PAST_H), now + timedelta(hours=FUTURE_H)

    src_to_out = {}          # source channel id -> output id ("WJLA.us")
    names = {}
    progs = collections.defaultdict(list)
    with gzip.open(fetch(FILE, cache), "rb") as fh:
        for ev, el in ET.iterparse(fh, events=("end",)):
            if el.tag == "channel":
                sid = el.get("id") or ""
                m = re.match(r"([A-Z0-9]+)-DT\.", sid)          # the main feed only, not -DT2 / -DT3 sub-channels
                if m and m.group(1) in wanted:
                    src_to_out[sid] = m.group(1) + ".us"
                    names[m.group(1) + ".us"] = next((d.text for d in el.findall("display-name") if d.text), m.group(1))
                el.clear()
            elif el.tag == "programme":
                out_id = src_to_out.get(el.get("channel"))
                if out_id:
                    st, en = parse_ts(el.get("start")), parse_ts(el.get("stop"))
                    if st and en and en > lo and st < hi:
                        title = (el.findtext("title") or "").strip()
                        desc = (el.findtext("desc") or "").strip()[:DESC_MAX]
                        body = f"<title>{escape(title)}</title>" + (f"<desc>{escape(desc)}</desc>" if desc else "")
                        progs[out_id].append(f'<programme start="{el.get("start")}" stop="{el.get("stop")}" channel="{out_id}">{body}</programme>')
                el.clear()
    channels = [f'<channel id="{cid}"><display-name>{escape(names[cid])}</display-name></channel>' for cid in sorted(progs)]
    stamp = now.strftime("%Y%m%d%H%M%S +0000")
    xml = ('<?xml version="1.0" encoding="UTF-8"?>\n' f'<tv generator-info-name="epg-locals" date="{stamp}">\n'
           + "\n".join(channels) + "\n" + "\n".join(p for cid in sorted(progs) for p in progs[cid]) + "\n</tv>\n")
    with gzip.open(os.path.join(out_dir, "locals.xml.gz"), "wb", compresslevel=9) as f:
        f.write(xml.encode("utf-8"))
    print(f"locals: {len(channels)} of {len(wanted)} wanted stations have listings, {sum(len(v) for v in progs.values())} programmes, "
          f"{os.path.getsize(os.path.join(out_dir, 'locals.xml.gz')) / 1e3:.0f} KB gz", file=sys.stderr)


if __name__ == "__main__":
    main()
