# Archiver Quick Start

## Prerequisites

- Python 3.11+ available as `python`
- Git
- Windows 10/11 if you want to use the included `.bat` launchers
- `ffmpeg.exe` and `ffprobe.exe` in `archiver.scripts/.dependencies/ffmpeg/`
- `yt-dlp.exe` in `archiver.scripts/.dependencies/yt-dlp/`

## 1. Set Up the Environment

Run:

```bash
python scripts/setup_environment.py
```

This creates `.venv/`, installs the Python packages, and reports whether the required media binaries are present.

## 2. Create a Site

Run:

```bash
python scripts/new_website.py
```

The wizard creates:

- `websites/Archiver-website-<slug>/`
- `persons/<slug>/`
- `start-<slug>.bat`

## 3. Start the Site

On Windows, run the generated `start-<slug>.bat`.

By default the site will be available at:

```text
http://127.0.0.1:5001
```

## 4. Enable the Operator Panel

Set an operator key before starting the site:

```batch
set ARCHIVER_OPERATOR_KEY=your-secure-password-here
```

If the key is set, the operator panel is available from the site navigation.

## 5. Configure Twitch Discovery

Set Twitch API credentials if you want to discover Twitch VODs:

```batch
set TWITCH_CLIENT_ID=your_client_id
set TWITCH_ACCESS_TOKEN=your_access_token
```

## Customization

Edit `websites/Archiver-website-<slug>/site.json` to change:

- site title
- streamer name and socials
- fonts
- landing page copy
- theme colors

Optional asset locations:

- `assets/favicon.ico`
- `theme/landing-motif.svg`

## Troubleshooting

`Python is not recognized`

- Install Python and add it to `PATH`.

Site shows no content

- The archive starts empty. Use the operator panel to discover or ingest material.

Twitch discovery fails

- Check `TWITCH_CLIENT_ID` and `TWITCH_ACCESS_TOKEN`.

Ingest commands fail immediately

- Check that `ffmpeg`, `ffprobe`, and `yt-dlp` exist in `.dependencies/`.
