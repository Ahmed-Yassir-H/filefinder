# Security review

Reviewed on 31 December 2026 for FileFinder 0.6.0, and updated the same day for 1.0.1. This is the project's own review, backed by automated tests. It is not an independent audit.

## What is protected

The user's documents, the search index made from them, and the questions they ask.

## Risks and protections

| Risk | Protection | Tests |
|---|---|---|
| Another website uses the local server | Host, Origin and a random token are checked on every request. The page cannot be shown inside another site | `test_security.py` |
| Another computer connects | The server listens only on 127.0.0.1 | `test_start.py` |
| Reading files outside the chosen folders | Real locations are checked before opening. Links are skipped, and network folders are refused | `test_scanner.py` |
| "Open file" starts a program or another file | The page sends a number, not a path. The file type and location are checked again | `test_watcher.py`, `test_api.py` |
| Harmful text in a document | It is shown as plain text. The page allows only its own scripts | `app.spec.ts` |
| A document gives orders to the AI model | The model has no tools. Statements need a real quote and no new numbers | `test_answers.py` |
| A file crashes or freezes a reader | Files are read in a helper process, which is stopped and replaced | `test_reader_process.py` |
| Very large or packed files | Limits on size, pages, pixels, unpacked size and time | `test_readers.py`, `test_ocr.py` |
| Data leaves the computer | No code that goes online, no usage reports, and Ollama's address is fixed | `test_real_app.py`, `test_meaning.py`, `test_answers.py`, `test_security.py` |
| The user's files are changed | Files are opened for reading only | `test_scanner.py`, `test_api.py` |
| Deleted data stays in the index | Secure deletion, and the index file is rebuilt | `test_store.py`, `test_api.py` |
| A swapped model file | Downloads must match a fixed SHA-256 fingerprint | Checked by `get_model.py` |

## Changes made by this review

1. **Files are now read in a separate process.** Before, a file that crashed the PDF library would have closed the app.
2. **A damaged index no longer stops the app from opening.** FileFinder makes a new one and says so.
3. **Network use is now checked by asking the operating system**, for the app and its helper, while indexing and searching. Earlier tests watched only Python code.
4. **Found later, in version 1.0.0:** if the helper process ended while it was still starting, the app could wait for up to 12 minutes. It now notices within a second.
5. **Found later, fixed in version 1.0.1:** ONNX Runtime can report usage to Microsoft. Version 1.0.0 switched this off just after loading it, but the library's notes say it may report its own start before that. FileFinder now blocks it before loading. No connection was seen in tests, but they could not rule it out.

## Dependencies

All 72 Python packages, including the tools that build the installers, were checked against the OSV database, and the interface packages with `npm audit`. GitHub also sends an alert when a new problem is found in one of them. One known problem was found:

- **Pillow 13.0.0, GHSA-rr9w-vmjp-9cg9 (moderate):** a crash in the ImageMath feature with a special TIFF picture. FileFinder does not use ImageMath and refuses TIFF files, so it is not affected. No fixed version was available on the day of the review.

## Known limits

- **Harmful programs on the same account** can read the index, as they can read the documents themselves. The index is not encrypted.
- **The helper process is not a full sandbox.** It limits crashes and endless work, but runs with the user's rights and has no memory limit.
- **The network test takes samples** about every 10 milliseconds, so it could miss an extremely short connection. Address look-ups made by the operating system are not covered.
- **Windows, the web view and Ollama** are separate programs with their own update and reporting behaviour.
- **The installers are not signed**, so Windows and macOS cannot confirm who made them. Download them only from this repository's releases page.
- **There are no automatic updates.** A security fix reaches people only when they install the new version.
- **AI answers can still be misleading.** The checks catch invented quotes and numbers, not every wrong wording.

## Reporting a problem

Please do not describe a security problem in a public issue. Use [private reporting](https://github.com/Ahmed-Yassir-H/filefinder/security/advisories/new) instead, which only the owner can read. You need a free GitHub account. Say which version you use and how to repeat the problem, and do not include real documents.
