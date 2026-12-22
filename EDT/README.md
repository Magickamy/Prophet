# EDT Frontend

This directory contains the self-hosted EDT web interface and its static assets.

- admin/, login/, noADMIN/, and noKV/: UI pages.
- Snippets/: UUID helper script and dictionary.
- Proxy-List/data/: locally hosted public proxy-list snapshots.

The Deploy EDT Pages GitHub Actions workflow publishes this directory to GitHub Pages.
The Worker reads the published pages from https://magickamy.github.io/Prophet.


Admin dashboard: the unified dashboard shell owns navigation, overview, and header actions. Existing configuration modules are presented inside its settings area; their configuration handlers and authenticated endpoints remain the source of truth.
