import { useRef, useState, type FormEvent } from "react";
import { search, type Hit, type Mode, type SearchResults } from "./api";

export function Search() {
  const [text, setText] = useState("");
  const [mode, setMode] = useState<Mode>("combined");
  const [results, setResults] = useState<SearchResults | null>(null);
  const [error, setError] = useState("");
  const latest = useRef(0);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    // Ignore an old answer that arrives after a newer search.
    const request = ++latest.current;
    try {
      const found = await search(text, mode);
      if (request !== latest.current) return;
      setResults(found);
      setError("");
    } catch (problem) {
      if (request !== latest.current) return;
      setResults(null);
      setError((problem as Error).message);
    }
  }

  return (
    <section aria-label="Search">
      <form role="search" onSubmit={(event) => void submit(event)}>
        <div className="row">
          <label htmlFor="query" className="hidden">
            What are you looking for?
          </label>
          <input
            id="query"
            type="search"
            maxLength={500}
            placeholder="Ask a question or type a few words"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" className="primary">
            Search
          </button>
        </div>
        <label>
          Find by{" "}
          <select value={mode} onChange={(event) => setMode(event.target.value as Mode)}>
            <option value="combined">Meaning and exact words</option>
            <option value="meaning">Meaning only</option>
            <option value="keyword">Exact words only</option>
          </select>
        </label>
      </form>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <p role="status">{results && describe(results)}</p>
      {results && results.hits.length > 0 && (
        <ol className="results">
          {results.hits.map((hit) => (
            <Result key={hit.file_id} hit={hit} />
          ))}
        </ol>
      )}
    </section>
  );
}

function describe({ hits, all_words, used_meaning }: SearchResults): string {
  if (hits.length === 0) {
    return used_meaning ? "I couldn't find it in your files." : "No files contain those words.";
  }
  const count = hits.length === 1 ? "1 file" : `${hits.length} files`;
  if (!all_words && !hits.some((hit) => hit.by_meaning)) {
    return `Nothing has all of those words together. Showing ${count} with some of them.`;
  }
  return `Found ${count}. Best match first.`;
}

function reason({ by_words, by_meaning }: Hit): string {
  if (by_words && by_meaning) return "Matching words and meaning";
  return by_words ? "Matching words" : "Similar meaning";
}

function Result({ hit }: { hit: Hit }) {
  return (
    <li>
      <h2>{hit.name}</h2>
      <p className="note">
        {hit.page === null ? "No page numbers in this file type" : `Page ${hit.page}`} · {reason(hit)}
      </p>
      <p className="snippet">
        {hit.snippet.map((part, index) =>
          part.match ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>,
        )}
      </p>
      <p className="note path">{hit.path}</p>
    </li>
  );
}
