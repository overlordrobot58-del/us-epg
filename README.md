# us-epg

A US TV guide (XMLTV) whose channel IDs are remapped to match one IPTV playlist's channel IDs.
Built twice a day from the free EPG Share US guide files by `build_epg.py`, using `mapping.json`
(provider channel ID -> EPG Share channel ID). Contains channel names and listings only; no logins.

Published at: `https://<user>.github.io/us-epg/epg.xml.gz` (also `epg.xml`, `status.json`).

## Local stations by call sign

`locals.xml.gz` holds listings for the local stations named in `locals_wanted.txt` (one call sign per line), with channel ids like
`WJLA.us`. It is built by `build_locals.py` from the same free EPG Share US locals file, for a rolling window, and is small
(about 1.4 MB). Contains station names and listings only; no logins.
