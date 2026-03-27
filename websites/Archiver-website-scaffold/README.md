# Archiver Website Scaffold

Template for creating a new thin streamer site over `Archiver-website-core-v2`.

## Creating a New Site

1. Copy this folder as `Archiver-website-<streamername>/`
2. Edit `site.json` with the streamer's details
3. Add a profile picture and favicon to `assets/`
4. Optionally add a landing motif SVG or custom CSS overrides in `theme/`
5. Optionally configure custom fonts and landing motion in `site.json`
6. Run: `PERSONS_ROOT=../../persons python app.py`

## Folder Contents

```text
Archiver-website-<name>/
|- app.py          # 24-line bootstrap (imports create_app from core)
|- site.json       # Site config: name, socials, themes, resources, branding
|- assets/         # favicon.ico, any site-specific images
`- theme/          # Optional landing SVG / CSS overrides served at /site-assets/
```

## site.json Reference

```jsonc
{
  "site_name": "Streamer Archive",       // Browser tab title
  "streamer_slug": "StreamerName",       // Must match persons/<slug>/
  "api_base_url": "/api",                // Leave as-is
  "streamer": {
    "name": "Streamer Name",             // Display name
    "pfp_url": "https://...",            // Profile picture URL (cached by the core)
    "language": ["en"],                  // ISO language codes
    "socials": {                         // All optional
      "twitch": "https://twitch.tv/...",
      "twitter": "https://x.com/...",
      "bluesky": "https://bsky.app/profile/...",
      "mastodon": "",
      "youtube": {
        "id": "UC...",
        "name": "ChannelName",
        "url_id": "https://youtube.com/channel/UC...",
        "url_name": "https://youtube.com/@ChannelName"
      },
      "discord": "https://discord.gg/...",
      "tiktok": "https://tiktok.com/@..."
    }
  },
  "resources": {                         // Shown in nav Resources dropdown
    "wiki": "https://...",
    "api_docs": "/swagger/index.html"
  },
  "branding": {                          // Optional shared branding hooks
    "fonts": {
      "stylesheets": [
        "https://fonts.googleapis.com/css2?family=Manrope:wght@400;500;700&family=Space+Grotesk:wght@500;700&display=swap"
      ],
      "body": "'Manrope', sans-serif",   // Applied site-wide
      "display": "'Space Grotesk', sans-serif", // Used by hero / major headings
      "mono": ""                         // Optional override for chips / tiny labels
    },
    "landing": {
      "kicker": "Independent archive",   // Optional line above the hero title
      "asset_url": "/site-assets/landing-motif.svg", // Optional SVG/image from assets/ or theme/
      "asset_alt": "Streamer sigil",
      "badge_labels": ["Streams", "VODs", "Clips"],
      "meta_bits": ["Since 2024", "Curated"],
      "marks": [
        { "top": "12%", "left": "10%", "delay_ms": 0 },
        { "bottom": "14%", "right": "8%", "delay_ms": 1200 }
      ]
    }
  },
  "themes": [
    {
      "name": "default",
      "start_time": 0,
      "dark": {
        "primary": ["#191521"],
        "secondary": ["#43444F"],
        "highlight": ["#E4E1E2", "#CD95E7"]
      },
      "light": {
        "primary": ["#F7F6F9"],
        "secondary": ["#789BCD"],
        "highlight": ["#43444F", "#7494cc"]
      }
    }
  ]
}
```

## Landing Motion Notes

- The shared core renders the animated landing scene around the profile picture.
- To customize it for a new site, you usually only need a different `branding.fonts` block in `site.json`.
- You can swap the motion copy, labels, and layout hints with `branding.landing` in `site.json`.
- You can give a site its own identity with an optional `/site-assets/landing-motif.svg` file in `theme/` or `assets/`.
- If you omit `asset_url`, the landing still gets the shared motion treatment from the core.

## What Does NOT Belong Here

- Flask route logic -> `Archiver-website-core-v2/archiver_website_core/app_factory.py`
- Templates or shared static assets -> `Archiver-website-core-v2/archiver_website_core/templates/` and `static/`
- Index/media/chat resolution logic -> `Archiver-website-core-v2/archiver_website_core/services/`
