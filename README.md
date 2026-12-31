# FileFinder

A private desktop app for Windows and Mac that finds your files by meaning. Ask "is my vehicle protected?" and it finds `1234.pdf`, because of the insurance certificate inside.

**Status: early development.** Milestone 4 of 7 is done: FileFinder has its full interface and keeps itself up to date. Reading scans and optional AI answers come next.

## What it does today

- Reads PDF, Word (.docx), text and Markdown files in folders you choose.
- Finds files by meaning, in English and Malay, even when your words are not in the file.
- Combines that with exact words, which are better for names and reference numbers.
- Shows the file, page and matching text, and says why each file was found.
- Finds an exact phrase when you put it in "quotes".
- Filters results by file type, date and folder, and opens a file in your normal program for it.
- Notices added, changed, renamed and deleted files by itself, usually within a few seconds. You can pause it.
- Lists files it could not read, and says why.
- Offers light and dark colours, and can delete all of its own data without touching your files.

## Practice results

These compare the ways of searching on 40 fake documents and 58 questions in English and Malay. **The settings were tuned on these same questions, so real use will score lower.** A separate test with unseen questions is planned.

| Search | Right file in top 5 | MRR | No-answer questions refused |
|---|---|---|---|
| Exact words | 33% | 0.30 to 0.31 | 9 of 12 |
| Meaning | 91% | 0.84 to 0.86 | 7 to 8 of 12 |
| Combined | 96% to 98% | 0.89 to 0.92 | 7 to 8 of 12 |

Ranges cover short pages and longer pages with unrelated text. MRR shows how near the top the right file is, where 1 is perfect. Run it yourself with `uv run python evaluation/evaluate.py`.

## Current limits

- Four or five of the 12 practice questions with no answer still got a wrong suggestion. Vague phrases can miss.
- Working out meanings is slow at first: about 25 seconds for 250 one-page text files on a 2021 laptop (Intel i5-1135G7). Exact words work before it finishes.
- Macs with an Intel processor are not supported, because the library that runs the model no longer supports them. Macs need macOS 14 or newer.
- Scanned pages and images are not readable yet.
- Word, text and Markdown results have no page number, because those files do not store fixed pages.
- Text in Word headers, footers, footnotes and text boxes is not read.
- Pausing lasts until you resume or close the app.
- A file moved from one chosen folder to another is read again.
- Links and hidden files are skipped. Network folders and files stored only online are not read.
- The Mac window has not been tried on a real Mac. The automatic tests run on Mac in a browser.

## Run it from source

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22.12 or newer. uv installs the right version of Python for you.

In the project folder, run:

```
uv sync
npm --prefix frontend ci
npm --prefix frontend run build
uv run python scripts/get_model.py
uv run filefinder
```

`get_model.py` downloads the model for finding files by meaning once (about 120 MB) and checks that it is the exact expected file. Without it, FileFinder still finds exact words.

If PowerShell blocks `npm`, use `npm.cmd` instead.

## Try it with fake files

Add the `samples` folder in the app, then ask `is my vehicle protected?` or `insurans kereta`. The answer is in `1234.pdf`, on page 2. Every sample is invented and made by `scripts/make_samples.py`.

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
- The app has no tracking and loads nothing from the internet. The model runs on your computer, and a test checks that the app's Python code opens no network connection while using it.
- Documents are opened for reading only. Removing a folder deletes its data from the index, never your files.
- **Open file** works only for documents inside your chosen folders.
- **Delete all app data** erases the index, your folder list and your settings. The downloaded model stays, because it holds nothing about you.
- The index holds text from your documents and is not encrypted. It stays in your user account's app data folder.

See [technical decisions](docs/decisions.md) for the reasons behind the design.

## Licence

[MIT](LICENSE). The model, [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), uses the Apache 2.0 licence and is downloaded separately.
