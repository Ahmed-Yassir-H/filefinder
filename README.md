# FileFinder

A private desktop app for Windows and Mac that will find your files by meaning.

**Status: early development.** Milestone 1 of 7 is a small app window with a protected local server. Search is not built yet.

## Run it from source

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22.12 or newer. uv installs the right version of Python for you.

In the project folder, run:

```
uv sync
npm --prefix frontend ci
npm --prefix frontend run build
uv run filefinder
```

If PowerShell blocks `npm`, use `npm.cmd` instead.

## Run the checks

```
uv run python scripts/check.py
```

The end-to-end tests use Microsoft Edge on Windows and Google Chrome on Mac and Linux.

To check for secrets before every push, install [Gitleaks](https://github.com/gitleaks/gitleaks) and run this once:

```
git config core.hooksPath .githooks
```

## Privacy

- The server listens only on `127.0.0.1`, so other computers cannot reach it.
- Every launch creates a new secret token, which stops other websites from using the server.
- The app has no tracking and loads nothing from the internet.

See [technical decisions](docs/decisions.md) for the reasons behind the design.

## Licence

[MIT](LICENSE)
