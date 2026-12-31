# FileFinder

A private desktop app for Windows and Mac that will find your files by meaning.

**Status: early development.** Milestone 2 of 7 is done: FileFinder reads documents and finds exact words. Finding files by meaning comes next.

## What it does today

- Reads PDF, Word (.docx), text and Markdown files in folders you choose.
- Finds words inside files, ignoring capital letters and accents, and shows the file, page and matching text.
- Finds an exact phrase when you put it in "quotes".
- Notices added, changed and deleted files when it starts, or when you press **Check for changes**.
- Lists files it could not read, and says why.

## Current limits

- Scanned pages and images are not readable yet.
- Word, text and Markdown results have no page number, because those files do not store fixed pages.
- Text in Word headers, footers, footnotes and text boxes is not read.
- Links and hidden files are skipped. Network folders and files stored only online are not read.
- The Mac window has not been tried on a real Mac. The automatic tests run on Mac in a browser.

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

## Try it with fake files

Add the `samples` folder in the app, then search for `policy number`. The answer is in `1234.pdf`, on page 2. Every sample is invented and made by `scripts/make_samples.py`.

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
- Documents are opened for reading only. Removing a folder deletes its data from the index, never your files.
- The index holds text from your documents and is not encrypted. It stays in your user account's app data folder.

See [technical decisions](docs/decisions.md) for the reasons behind the design.

## Licence

[MIT](LICENSE)
