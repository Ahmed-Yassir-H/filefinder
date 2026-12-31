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

**Update in milestone 6:** files are now read in a separate process. See decision 21.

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
| multilingual-e5-small, compressed | 113 MB | 0.85 | 0.74 | 0 of 12 |
| multilingual-e5-small, full | 449 MB | 0.89 | 0.78 | 0 of 12 |
| **multilingual MiniLM, compressed** | 113 MB | **0.92** | **0.91** | 7 to 8 of 12 |

MiniLM was chosen. The plan expected E5 to win, but E5 gives related and unrelated text almost the same score, so it cannot tell when there is no answer.

**Fairness:** the final part size suits MiniLM. With larger parts, compressed E5 did better on long pages (MRR 0.85, meaning only), but still could not recognise questions with no answer.

## 10. Small parts for meaning, larger chunks for words

MiniLM reads only about 128 word pieces at once, so each chunk is split into parts of up to 300 characters. The result shows the part that matched.

**One at a time:** the compressed model gives a text slightly different numbers when others are processed beside it. A test on another processor showed this clearly. Parts are therefore processed alone, so the same text always gets the same result.

**Trade-off:** more parts take more time and space to index.

## 11. How the two searches are combined

Reciprocal Rank Fusion gives a file points for being near the top of either list. It uses positions, not scores, because the two kinds of score cannot be compared. A file containing every word gets double points.

Files matching only some of the words are left out when meaning is available, because including them lowered the MRR in every practice test.

A similarity below 0.325 counts as unrelated. A higher value refuses more questions that have no answer, but misses more right files. For finding files, missing the right one is the worse mistake.

## 12. Meanings are kept in memory with NumPy

The plan was to use the sqlite-vec extension. In a test with 50,000 passages it took about 345 ms per search, against 3 ms for NumPy with a copy in memory. NumPy was needed anyway, so this also removes a dependency.

**Trade-off:** 50,000 parts use about 77 MB of memory.

## 13. The model is downloaded by a separate script

The app contains no code that goes online. The script pins an exact version and checks its fingerprint. ONNX Runtime can report usage to Microsoft on Windows, so FileFinder blocks that before loading it.

## 14. Events are hints, and scans find the truth

The watchdog library reports file changes. FileFinder does not trust the details. An event only starts a scan of that folder, which compares the real files with the index. A missed, repeated or misleading event therefore cannot damage the index.

FileFinder waits for one quiet second first, because saving a file causes several events. A full check every 15 minutes catches anything that was not reported.

**Avoiding endless scans:** reading a file, or saving the index, must not look like a change. Both have tests.

**Trade-off:** one change makes FileFinder list the whole folder again. Unchanged files are not opened. In a test with 1,000 files, a scan with no changes took about 0.05 seconds.

## 15. Renamed files keep their text and meanings

A new file with exactly the same content as a missing one is treated as renamed, so the slow work is not repeated. The content is compared by its SHA-256 fingerprint, not by name or date.

## 16. The page names files by number

"Open file" sends the number of an indexed file, never a path. Before opening it, the server checks again that it is a supported document really inside a chosen folder. A harmful page or an outdated index cannot make FileFinder open a program or another file.

## 17. Deleting app data empties the index file

The index is emptied and rebuilt while the app runs, instead of deleting a file that is in use. A test checks that no old text or file names remain in it.

## 18. Reading scans with Tesseract inside a Python package

The tesserocr package contains Tesseract for Windows and Mac, so nobody has to install a separate program. The small "fast" language files for English and Malay are downloaded once and checked by fingerprint.

In a PDF, only pages without any text are treated as scans. If Tesseract is not confident about a picture, its text is ignored, because photos without text produce nonsense words.

**Safety:** only real JPG and PNG files are opened, and very large pictures are refused before they are unpacked.

**Limits:** sideways and strongly tilted pages are not corrected. The package needs macOS 15.

## 19. AI answers must prove themselves

A small model makes mistakes, and a document can contain text that tries to give it orders. FileFinder therefore treats the model's reply as untrusted:

1. If search finds no good evidence, the model is not asked at all.
2. The model gets only the best passages and no tools, so it cannot do anything except write.
3. It must return a fixed form: each statement with a passage number and an exact quote.
4. FileFinder checks that the quote is in that passage, and that the statement has no numbers that the passage lacks.
5. Statements that fail are thrown away. If none are left, the answer is "I couldn't find it".

**Limit:** a true quote can still be described wrongly, so the quote and an "open" button are always shown.

**What testing changed:** the model first missed answers on the next page of the right file. It now also gets the passages before and after the best one.

## 20. Ollama is optional and fixed to this computer

Ollama runs the chat model because it is easy to install on both systems, and people without it lose nothing else. Its address is written in the code as 127.0.0.1 and ignores environment variables. Ollama can also offer online models, so a model that names a remote computer is never used.

Answers are written only when asked for, because each one takes several seconds of full processor use.

## 21. A helper process reads the files

The PDF, picture and text-recognition libraries are written in C and C++, where a harmful file can crash the whole program. They now run in a helper process. If it crashes or takes too long, that file is listed as a problem and a new helper reads the next one.

The helper answers in plain JSON. Python's usual way of sending objects between processes can run code when it unpacks them, which would give a harmful file a way back into the app.

**Trade-off:** starting the helper takes about a second, once.

## 22. A damaged index is replaced

The index can always be made again from the user's files. If it is damaged, FileFinder deletes only the index, starts a new one and asks the user to add their folders again. A temporary error, such as a locked file, never causes this.

## 23. The final questions were saved before they were used

Settings tuned on a set of questions fit those questions too well. The final set was written after the settings were frozen, and saved in Git before the first run. Its score was lower than the practice score, which is what an honest test should be able to show.

## 24. Installers

PyInstaller packs Python, the interface and the models, so people need no developer tools. NSIS makes the Windows installer and macOS's own tools make the Mac one. Both build recipes run the real-app tests again on the finished program, to catch parts that were left out.

The Windows installer uses one fixed folder in the user's account. The uninstaller deletes that whole folder, so letting people choose it could put their own files at risk. It keeps the search index unless asked.

**Trade-off:** the apps are not signed, because certificates cost money. Windows and macOS show a warning.

## 25. The demo site plays back real results

The models do not run in a web page. The demo uses the real interface with results saved beforehand by the real app, from invented files. It says so, and it refuses other questions instead of pretending.

## 26. A helper that dies while starting

On Windows, a connection does not report that the helper is gone if it ends before taking over its side. The app then waited for up to 12 minutes. It now also checks twice a second whether the helper process is alive. A test that stopped at the wrong moment by chance revealed this.
