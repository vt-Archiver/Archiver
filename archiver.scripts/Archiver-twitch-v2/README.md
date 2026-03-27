# Archiver-twitch-v2

Thin wrapper over `Archiver-core-v2`.

This folder intentionally contains no Twitch ingest logic of its own.

Usage:

```bash
python archiver_twitch_v2.py discover --channel michimochievee
python archiver_twitch_v2.py ingest-vod --streamer MichiMochievee --vod-id 2125456565
```
