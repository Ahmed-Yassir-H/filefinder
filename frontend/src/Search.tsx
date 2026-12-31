import { useRef, useState, type FormEvent } from "react";
import { search, type Hit, type SearchResults } from "./api";

export function Search() {
  const [text, setText] = useState("");
  const [results, setResults] = useState<SearchResults | null>(null);
  const [error, setError] = useState("");
  const latest = useRef(0);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!text.trim()) return;
    // Ignore an old answer that arrives after a newer search.
    const request = ++latest.current;
    try {
      const found = await search(text);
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
      <form role="search" className="row" onSubmit={(event) => void submit(event)}>
        <label htmlFor="query" className="hidden">
          Words to find
        </label>
        <input
          id="query"
          type="search"
          maxLength={500}
          placeholder="Words inside your files, such as: policy number"
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <button type="submit" className="primary">
          Search
        </button>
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

function describe({ hits, all_words }: SearchResults): string {
  if (hits.length === 0) return "No files contain those words.";
  const count = hits.length === 1 ? "1 file" : `${hits.length} files`;
  return all_words
    ? `Found ${count}.`
    : `Nothing has all of those words together. Showing ${count} with some of them.`;
}

function Result({ hit }: { hit: Hit }) {
  return (
    <li>
      <h2>{hit.name}</h2>
      <p className="note">{hit.page === null ? "No page numbers in this file type" : `Page ${hit.page}`}</p>
      <p className="snippet">
        {hit.snippet.map((part, index) =>
          part.match ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>,
        )}
      </p>
      <p className="note path">{hit.path}</p>
    </li>
  );
}
