# Archiver-website-michimochievee

Thin streamer site for **Michi Mochievee** over `Archiver-website-core-v2`.

## Running

```bash
PERSONS_ROOT=../../persons ARCHIVER_PORT=5001 ARCHIVER_DEBUG=true python app.py
```

Then open `http://127.0.0.1:5001`.

## Contents

| File | Purpose |
|------|---------|
| `app.py` | 24-line bootstrap — imports `create_app` from core, passes this folder as site root |
| `site.json` | Streamer config: name, socials, 5 themes, resources, branding (fonts + landing motion) |
| `assets/` | Favicon and site-specific images |
| `theme/` | Optional site-specific assets and overrides, including `landing-motif.svg` |

## Themes

Themes auto-switch by date (`start_time` in `site.json`). Current theme lineup:

| Theme | Active from | Note |
|-------|------------|------|
| original | Apr 2024 | Purple + red on dark |
| summer | Sep 2024 | Warm pastels |
| hotdog | Oct 27–Nov 3, 2024 | Meme model (limited) |
| teen | Dec 2024 | Soft purple |
| bunny | Feb 2025 | Current default |

Users can switch themes manually via the nav dropdown and toggle dark/light mode.

## Branding

The landing page now uses the shared core motion system with Michi-specific configuration from `site.json` plus the site asset at `theme/landing-motif.svg`. Fonts are also configured in `site.json`, so future streamer sites can swap typography and the landing motif without reworking the shared templates.

## Architecture

All Flask logic, templates, and shared assets live in `Archiver-website-core-v2`. See its [README](../Archiver-website-core-v2/README.md) for frontend architecture, API docs, and CSS reference.
