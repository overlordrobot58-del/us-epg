# us-epg

A US TV guide (XMLTV) whose channel IDs are remapped to match one IPTV playlist's channel IDs.
Built twice a day from the free EPG Share US guide files by `build_epg.py`, using `mapping.json`
(provider channel ID -> EPG Share channel ID). Contains channel names and listings only; no logins.

Published at: `https://<user>.github.io/us-epg/epg.xml.gz` (also `epg.xml`, `status.json`).
