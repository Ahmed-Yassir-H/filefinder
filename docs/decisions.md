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

Search first looks for passages containing every word. If there are none, it accepts any of the words and tells the user. Each file appears once, with its best passage.

Every typed word is quoted before it reaches SQLite, so special search commands are treated as ordinary words.

## 7. Chunks of up to 1,000 characters

Long pages are split at paragraphs or sentences where possible, with a small overlap. Chunks never cross pages, so each has one correct page number. The size also suits the meaning search planned next.

**Limit:** a sentence that continues on the next page is split.

## 8. Really deleting removed text

SQLite normally leaves deleted text in its file until the space is reused. FileFinder turns on secure deletion, and a test checks that removed text is gone from the index files.
