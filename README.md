# FileFinder

A private desktop app for Windows and Mac that finds your files by meaning. Ask "is my vehicle protected?" and it finds `1234.pdf`, because of the insurance certificate inside.

**Status: early development.** Milestone 6 of 7 is done: search quality, security and speed have been tested. Installers and a demo come next.

## What it does today

- Reads PDF, Word (.docx), text and Markdown files in folders you choose.
- Reads printed English and Malay text in scanned PDFs and in JPG and PNG pictures.
- Finds files by meaning, in English and Malay, even when your words are not in the file.
- Combines that with exact words, which are better for names and reference numbers.
- Shows the file, page and matching text, and says why each file was found.
- Finds an exact phrase when you put it in "quotes".
- Filters results by file type, date and folder, and opens a file in your normal program for it.
- Notices added, changed, renamed and deleted files by itself, usually within a few seconds. You can pause it.
- Writes short AI answers, if you turn them on. Each one shows the exact words it is based on and opens the source.
- Lists files it could not read, and says why.
- Offers light and dark colours, and can delete all of its own data without touching your files.

## Results

Tested on 58 fake documents and 77 questions in English and Malay that were written after the settings were frozen, and never used for tuning:

| Search | Right file in top 5 | MRR | No-answer questions refused |
|---|---|---|---|
| Exact words | 48% | 0.42 | 13 of 16 |
| Meaning | 87% | 0.80 | 10 of 16 |
| **Combined** | **90%** | **0.84** | 10 of 16 |

MRR shows how near the top the right file is, where 1 is perfect. With 50,000 passages, a typical combined search took 34 ms on a 2021 laptop. The [full results](docs/results.md) list every failure and explain the limits of the test.
## AI answers

AI answers are off at first, and search works fully without them. To use them:

1. Install [Ollama](https://ollama.com), a free program that runs AI models on your computer (about 2 GB).
2. In a terminal, run `ollama pull qwen3.5:2b` (about 2.7 GB).
3. In FileFinder, open **Folders and settings** and tick **Offer AI answers**.

FileFinder checks every statement before showing it. The quote must really be in the named passage, and the statement must not contain a number that the passage does not. Anything else is thrown away, and if nothing is left it says "I couldn't find it".

In the final test, 14 of 24 answers were right, 8 questions got no answer although there was one, and 2 answers were unhelpful. All 16 questions without an answer were refused. A typical answer took 8 seconds on a 2021 laptop (Intel i5-1135G7). See the [full results](docs/results.md).

## Current limits

- AI answers can still be wrong or misleading. The checks catch invented quotes and numbers, not every mistake in wording.
- Handwriting is not supported, and pages that are sideways or tilted by about 5 degrees or more are usually not read. Text from scans can contain mistakes.
- Scans are slow to index: about one second for a full page on the same laptop.
- In the final test, 6 of 16 questions with no answer still got a wrong suggestion, and 6 of 61 right files were missed. Vague phrases can miss.
- Working out meanings is slow at first: about 25 seconds for 250 one-page text files on a 2021 laptop (Intel i5-1135G7). Exact words work before it finishes.
- Macs with an Intel processor are not supported, because the library that runs the model no longer supports them. Macs need macOS 15 or newer, because of the library that reads scans.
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

`get_model.py` downloads the model for finding files by meaning and the language files for reading scans, once (about 130 MB). It checks that they are the exact expected files. Without them, FileFinder still finds exact words in ordinary documents.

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
- The app has no tracking and loads nothing from the internet. The model runs on your computer, and a test asks the operating system to confirm that the app only connects to itself while indexing and searching.
- Documents are opened for reading only. Removing a folder deletes its data from the index, never your files.
- AI answers use only the Ollama program on your computer. FileFinder never uses Ollama's online models. Ollama is a separate program that checks for its own updates.
- **Open file** works only for documents inside your chosen folders.
- **Delete all app data** erases the index, your folder list and your settings. The downloaded model stays, because it holds nothing about you.
- The index holds text from your documents and is not encrypted. It stays in your user account's app data folder.

See the [security review](docs/security.md) for the protections and their limits, and [technical decisions](docs/decisions.md) for the reasons behind the design.

## Licence

[MIT](LICENSE). The model, [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2), and the Tesseract language files use the Apache 2.0 licence and are downloaded separately.
