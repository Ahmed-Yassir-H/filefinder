# Quality and speed results

Measured on 31 December 2026 with FileFinder 0.6.0, on a Windows 11 laptop (Intel i5-1135G7, 16 GB memory, no separate graphics card).

## The final test

58 fake documents and 77 questions in English and Malay: 61 with an answer and 16 without. The files have unhelpful names such as `xq22.pdf` and are real PDF, Word, text, Markdown and picture files, including scans. They went through the whole app.

**Why the score is fair:** the search settings were frozen first. The questions were then written and saved in Git (commit `74433a6`) before the first scoring run. Nothing was changed afterwards because of the results. The first attempt to run it stopped on a missing import before any question was asked.

The history of this project was tidied up once, on 2 January 2027. Some commit messages and documents became shorter, and most commits got a new number, so the number above was updated. The questions, the settings, the results, and the order and dates of all commits stayed the same.

| Search | Right file first | Recall@5 | Likely range | MRR | Right page | No-answer refused | Typical time |
|---|---|---|---|---|---|---|---|
| Exact words | 39% | 48% | 34% to 59% | 0.42 | 15 of 15 | 13 of 16 | 6 ms |
| Meaning | 74% | 87% | 79% to 95% | 0.80 | 25 of 27 | 10 of 16 | 8 ms |
| **Combined** | **79%** | **90%** | 82% to 97% | **0.84** | 26 of 28 | 10 of 16 | 10 ms |

- **Recall@5:** how often the right file is in the top five.
- **Likely range:** how much Recall@5 could differ with other questions of this kind (95% bootstrap interval). With 61 questions the range is wide.
- **MRR:** how near the top the right file is, where 1 is always first.
- **Right page:** counted only for PDFs that were found, because other files have no fixed pages.

### Recall@5 by kind of question

| Kind | Count | Exact words | Meaning | Combined |
|---|---|---|---|---|
| Exact words | 9 | 100% | 78% | 100% |
| Reworded | 34 | 44% | 82% | 82% |
| Other language | 14 | 14% | 100% | 100% |
| Misspelled | 4 | 75% | 100% | 100% |

### What combined search got wrong

It did not find the right file for:

- "how much do I pay every month for my car?" (a car loan agreement)
- "my dissertation idea" (a final year project proposal)
- "my résumé" (a CV that never uses either word)
- "foods I must avoid" (allergy test results)
- "things to bring on holiday" (a packing list headed "For the island")
- "mobile internet package" (a prepaid phone plan)

It suggested an unrelated file for 6 of the 16 questions without an answer. An example is a train and toll claim for "my flight to London".

### AI answers

24 questions had a fact to check, and 16 had no answer.

| Result | Count |
|---|---|
| Right | 14 of 24 |
| No answer given, although there was one | 8 of 24 |
| Wrong or unhelpful | 2 of 24 |
| Correctly refused, when there was no answer | 16 of 16 |

The typical time was 8 seconds and the longest 15 seconds. The two wrong answers were true quotes that did not answer the question.

## Practice results

The settings were chosen with a separate practice set of 40 documents and 58 questions. Combined search scored 96% to 98% Recall@5 there. The lower final score shows why unseen questions matter.

## Speed with a large index

An index of 5,000 files and 50,000 passages, with invented text and random meanings (138 MB):

| Action | Time |
|---|---|
| Combined search, typical | 34 ms |
| Combined search, slow (95th percentile) | 42 ms |
| Opening and checking the index | 0.4 s |
| Loading the model, done in the background at start | about 1.2 s |

The test used at most 687 MB of memory.

## Limits of these tests

- The documents are invented and shorter and tidier than real ones. One person wrote both the documents and the questions.
- Real folders have many more files, so more of them can look similar.
- The scans are clean computer-made pictures, not real photos.

## Run them yourself

```
uv run python evaluation/final_test.py --answers
uv run python evaluation/evaluate.py
uv run python evaluation/speed.py
```

Do not use the final questions to improve the settings. Write new ones first.
