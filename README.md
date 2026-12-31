# FileFinder

A private desktop app for Windows and Mac that finds your files by meaning. Ask "is my vehicle protected?" and it finds `1234.pdf`, because of the insurance certificate inside.

**[Try the demo in your browser](https://ahmed-yassir-h.github.io/filefinder/)** (real results, saved from fake files) or **[download it for Windows or Mac](https://github.com/Ahmed-Yassir-H/filefinder/releases/latest)**.

![FileFinder answering "is my vehicle protected?" with page 2 of 1234.pdf](docs/images/search.png)

## The problem

Files get names like `scan0007.pdf` or `untitled (3).docx`, so searching by name fails. Searching for exact words fails too when you remember the idea but not the wording, or when the file is in another language. Online tools can help, but they need your documents.

FileFinder reads the files on your own computer, finds them by meaning in English and Malay, and sends nothing anywhere.

## What it does

- Reads PDF, Word (.docx), text and Markdown files, and printed text in scans and JPG or PNG pictures.
- Combines searching by meaning with exact words, which are better for names and reference numbers.
- Shows the file, page and matching text, says why each file was found, and opens it.
- Filters by file type, date and folder.
- Notices added, changed, renamed and deleted files by itself, usually within a few seconds.
- Writes short AI answers, if you turn them on. Each one is based on exact words from a file.
- Lists files it could not read, and says why.
- Offers light and dark colours, and can delete all of its own data without touching your files.

| An optional AI answer, from a scanned page | Folders and settings |
|---|---|
| ![An AI answer with its source](docs/images/answer-dark.png) | ![The folders and settings screen](docs/images/settings.png) |

## Results

Tested on 58 fake documents and 77 questions in English and Malay. The questions were written after the settings were frozen, and never used for tuning:

| Search | Right file in top 5 | MRR | No-answer questions refused |
|---|---|---|---|
| Exact words | 48% | 0.42 | 13 of 16 |
| Meaning | 87% | 0.80 | 10 of 16 |
| **Combined** | **90%** | **0.84** | 10 of 16 |

MRR shows how near the top the right file is, where 1 is perfect. With 50,000 passages, a typical combined search took 34 ms on a 2021 laptop. The [full results](docs/results.md) list every failure and explain the limits of the test.

## Install

The installers contain everything except the optional AI answers, and work without the internet. They are attached to the [releases](../../releases) of this repository.

**Windows 10 or 11:** run `FileFinder-…-windows-setup.exe`. It installs for your account only, so it needs no administrator rights. The app is not signed, because signing certificates cost money, so Windows may warn you. Choose **More info**, then **Run anyway**, but only if you got the file from here.

**Mac with an Apple processor, macOS 15 or newer:** open `FileFinder-…-mac.dmg` and drag FileFinder to Applications. The app is not signed by Apple, so the first start is blocked. Open **System Settings → Privacy & Security** and choose **Open Anyway**.

Each installer has a `.sha256` file with its fingerprint, to check that the download is complete.

### AI answers

These are off at first, and search works fully without them.

1. Install [Ollama](https://ollama.com), a free program that runs AI models on your computer (about 2 GB).
2. In a terminal, run `ollama pull qwen3.5:2b` (about 2.7 GB).
3. In FileFinder, open **Folders and settings** and tick **Offer AI answers**.

FileFinder checks every statement before showing it. The quote must really be in the named passage, and the statement must not contain a number that the passage does not. Anything else is thrown away, and if nothing is left it says "I couldn't find it".

In the final test, 14 of 24 answers were right, 8 questions got no answer although there was one, and 2 answers were unhelpful. All 16 questions without an answer were refused. A typical answer took 8 seconds.

## How it works

```mermaid
flowchart TB
    subgraph computer["Your computer"]
        files[("Your files<br/>read only")]
        window["App window<br/>React"]
        subgraph app["FileFinder app"]
            server["Local server, FastAPI<br/>127.0.0.1 and a secret token"]
            watcher["Watcher<br/>notices changes"]
            indexer["Indexer<br/>splits text into passages"]
            search["Search<br/>combines two rankings"]
            checker["Answer checker<br/>proves every quote"]
        end
        helper["Helper process<br/>PDF, Word, pictures, OCR"]
        index[("Index, SQLite<br/>text, words, meanings")]
        model["Meaning model<br/>MiniLM on ONNX Runtime"]
        ollama["Ollama, optional<br/>small chat model"]
    end
    window <--> server
    files --> watcher --> indexer
    indexer <-- "file bytes, then text" --> helper
    indexer --> index
    indexer --> model
    server --> search --> index
    search --> model
    server --> checker <--> ollama
    search -- "best passages" --> checker
```

1. The indexer finds files in the folders you choose. A separate helper process reads them, so a harmful file cannot crash the app.
2. Text is split into short passages. Each keeps its file and page.
3. The meaning model turns each passage into 384 numbers. Passages with similar meanings get similar numbers.
4. A question is searched twice: for its words and for its meaning. Reciprocal Rank Fusion combines both rankings.

The reasons behind the design, including choices that testing changed, are in [technical decisions](docs/decisions.md).

## Privacy

- The app has no tracking and no code that goes online. A test asks the operating system to confirm that it only connects to itself while indexing and searching.
- Documents are opened for reading only. Removing a folder deletes its data from the index, never your files.
- The local server accepts only FileFinder's own window. Other computers and websites are refused.
- AI answers use only the Ollama program on your computer, and never its online models. Ollama is a separate program that checks for its own updates.
- The index holds text from your documents and is not encrypted. It stays in your account's app data folder, and **Delete all app data** erases it.

The [security review](docs/security.md) lists the protections and their limits.

## Limits

- In the final test, 6 of 61 right files were missed, and 6 of 16 questions with no answer still got a wrong suggestion.
- AI answers can be wrong or misleading. The checks catch invented quotes and numbers, not every mistake in wording.
- Handwriting is not supported, and pages that are sideways or tilted by about 5 degrees or more are usually not read.
- The first indexing takes time: about 25 seconds for 250 one-page text files, and about one second per scanned page, on a 2021 laptop. Exact words work before it finishes.
- Only PDFs have page numbers, because the other formats do not store fixed pages.
- Text in Word headers, footers, footnotes and text boxes is not read.
- Hidden files, links, network folders and files stored only online are skipped.
- Macs with an Intel processor are not supported.
- The Mac app is built and tested automatically, but its window has not been tried by a person on a real Mac.

## Run it from source

You need [Git](https://git-scm.com), [uv](https://docs.astral.sh/uv/) and [Node.js](https://nodejs.org) 22.12 or newer. uv installs the right version of Python for you. In the project folder, run:

```
uv sync
npm --prefix frontend ci
npm --prefix frontend run build
uv run python scripts/get_model.py
uv run filefinder
```

`get_model.py` downloads the models once (about 130 MB) and checks that they are the exact expected files. If PowerShell blocks `npm`, use `npm.cmd`.

**Try it with fake files:** add the `samples` folder in the app, then ask `is my vehicle protected?` or `insurans kereta`. Every sample is invented.

| To do this | Run |
|---|---|
| Run every check | `uv run python scripts/check.py` |
| Repeat the final quality test | `uv run python evaluation/final_test.py` |
| Build the installer for your system | `uv run --group build python scripts/build_app.py` |
| Scan for secrets before every push | `git config core.hooksPath .githooks`, once, with [Gitleaks](https://github.com/gitleaks/gitleaks) installed |

Building the Windows installer needs [NSIS](https://nsis.sourceforge.io).

## Code signing policy

The installers are not signed yet. The [code signing policy](docs/code-signing-policy.md) explains the plan, who approves releases, and what happens to your data.

## Licence

[MIT](LICENSE). The model [paraphrase-multilingual-MiniLM-L12-v2](https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2) and the Tesseract language files use the Apache 2.0 licence. The installed app includes the licences of all its parts in `THIRD_PARTY_NOTICES.txt`.
