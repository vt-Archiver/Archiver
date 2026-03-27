# Archiver-website-core-v2

Shared Flask website runtime for Archiver v2.

Thin streamer sites should stay small: `app.py`, `site.json`, local assets, and theme files. Shared behavior belongs here.

## Responsibilities

- Read `persons/<streamer>/person/index.sqlite`
- Resolve items by `media_key` and legacy aliases
- Serve browse, playback, chat, emote, and operator endpoints
- Render the shared templates and static assets

## Running

From a thin site directory:

```bash
PERSONS_ROOT=../../persons ARCHIVER_PORT=5001 ARCHIVER_DEBUG=true python app.py
```

Environment variables:

| Variable | Default | Description |
|----------|---------|-------------|
| `PERSONS_ROOT` | required | Path to the `persons/` directory |
| `ARCHIVER_HOST` | `127.0.0.1` | Bind address |
| `ARCHIVER_PORT` | `5000` | HTTP port |
| `ARCHIVER_DEBUG` | `false` | Enable Flask debug mode |
| `ARCHIVER_SITE_ROOT` | required when running the core directly | Path to a thin site root |

## Tests

```bash
.\.venv\Scripts\python -m pytest websites/Archiver-website-core-v2 -v
```

## Layout

```text
archiver_website_core/
+-- api/
+-- services/
+-- templates/
+-- static/
+-- app_factory.py
+-- site_config.py
+-- operator_console.py
```

## Frontend Notes

- `static/js/config-store.js` owns shared config, theme state, and browse bootstrap data.
- HTML partials are loaded with `loadPartials.js`.
- Component styles stay close to the component folders in `static/`.
- The current CSS is desktop-first and uses `max-width` media queries.

## UI Conventions

These are project conventions, not hard rules for every sentence of markup:

- Prefer theme variables over hardcoded colors.
- Keep spacing and radius values on the existing token scale.
- Add labels and focus styles for interactive elements.
- Keep new page scripts as ES modules.
- Use events or module state instead of adding new `window.*` globals.

Avoid:

- adding a build step
- hardcoding themed colors
- changing API response shapes just to satisfy frontend code
- putting shared backend behavior into thin site folders

## Thin Sites

Current thin sites:

- `websites/Archiver-website-michimochievee/`
- `websites/Archiver-website-scaffold/`
