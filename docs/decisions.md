# Technical decisions

A short record of the main choices and their reasons.

## 1. A local web server inside a desktop window

FastAPI does the work and React draws the interface. pywebview shows it in the web view already built into Windows and macOS, so the app does not need to include a whole browser.

**Trade-off:** the two systems use different browser engines, so both need testing.

## 2. Three checks on every API request

Listening on `127.0.0.1` is not enough, because a website open in a browser can still send requests to it. The server also checks the Host header, the Origin header and a random token made at each launch.

The token reaches the page in the part of the address after `#`, which browsers do not send to servers.

**Limit:** this does not protect against harmful software already running under the same user account.

## 3. Permissive licences

FileFinder uses the MIT licence. PyMuPDF was not chosen for reading PDFs because its AGPL licence adds obligations.

## 4. Automatic checks

Linux checks run on every push. Windows and Mac checks run on milestone tags, because they use more of GitHub's free allowance.

## 5. Reading files safely

Reader code receives only the bytes of a file, so it cannot change the file. Before opening one, the scanner checks that its real location is inside a chosen folder. Links are skipped, because they can lead elsewhere.

Limits on size, pages and time stop one huge file from blocking the rest. Files that OneDrive or iCloud would need to download are never opened.

**Limit:** the PDF library runs inside the app, so a file that crashes the library would close the app. The time limit is checked between pages, not during one.

## 6. Keyword search with SQLite FTS5

SQLite needs no separate program and keeps everything in one file. Results use BM25 ranking, which favours passages where the search words are frequent but rare elsewhere.

Search first looks for passages containing every word. If there are none, and searching by meaning is not available, it accepts any of the words and tells the user. Each file appears once, with its best passage.

Every typed word is quoted before it reaches SQLite, so special search commands are treated as ordinary words.

## 7. Chunks of up to 1,000 characters

Long pages are split at paragraphs or sentences where possible, with a small overlap. Chunks never cross pages, so each has one correct page number. Decision 10 explains how chunks are split again for meaning.

**Limit:** a sentence that continues on the next page is split.

## 8. Really deleting removed text

SQLite normally leaves deleted text in its file until the space is reused. FileFinder turns on secure deletion, and a test checks that removed text is gone from the index files.

## 9. The model for finding files by meaning

Three versions were compared on the practice questions. All run on the computer through ONNX Runtime, without a separate program. "Long pages" have unrelated text around the answer.

| Model | Size | MRR, combined, short pages | MRR, combined, long pages | No-answer refused |
|---|---|---|---|---|
| multilingual-e5-small, compressed | 113 MB | 0.85 | 0.69 | 0 of 12 |
| multilingual-e5-small, full | 449 MB | 0.89 | 0.78 | 0 of 12 |
| **multilingual MiniLM, compressed** | 113 MB | **0.92** | **0.89** | 7 to 8 of 12 |

MiniLM was chosen. The plan expected E5 to win, but E5 gives related and unrelated text almost the same score, so it cannot tell when there is no answer.

**Fairness:** the final part size suits MiniLM. With larger parts, compressed E5 did better on long pages (MRR 0.85, meaning only), but still could not recognise questions with no answer.

## 10. Small parts for meaning, larger chunks for words

MiniLM reads only about 128 word pieces at once, so each chunk is split into parts of up to 300 characters. The result shows the part that matched.

**Trade-off:** more parts take more time and space to index.

## 11. How the two searches are combined

Reciprocal Rank Fusion gives a file points for being near the top of either list. It uses positions, not scores, because the two kinds of score cannot be compared. A file containing every word gets double points.

Files matching only some of the words are left out when meaning is available, because including them lowered the MRR in every practice test.

A similarity below 0.325 counts as unrelated. A higher value refuses more questions that have no answer, but misses more right files. For finding files, missing the right one is the worse mistake.

## 12. Meanings are kept in memory with NumPy

The plan was to use the sqlite-vec extension. In a test with 50,000 passages it took about 345 ms per search, against 3 ms for NumPy with a copy in memory. NumPy was needed anyway, so this also removes a dependency.

**Trade-off:** 50,000 parts use about 77 MB of memory.

## 13. The model is downloaded by a separate script

The app contains no code that goes online. The script pins an exact version and checks its fingerprint. ONNX Runtime can report usage to Microsoft on Windows, so FileFinder turns that off.
