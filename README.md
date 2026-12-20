# Prophet

Self-hosted Cloudflare Worker and EDT web interface.

## Repository layout

- _worker.js: Cloudflare Worker entry point.
- wrangler.toml: Worker deployment configuration.
- EDT/: self-hosted web UI, UUID snippets, dictionary, and proxy-list snapshots.
- CHANGELOG: Worker and project change history.

## GitHub Pages

The Deploy EDT Pages workflow publishes the contents of EDT/ to:

https://magickamy.github.io/Prophet

In repository Settings -> Pages, set the publishing source to GitHub Actions.

The Worker uses that Pages site for its login/admin/error pages. Static data files are exposed through a restricted same-origin /assets/ route.
