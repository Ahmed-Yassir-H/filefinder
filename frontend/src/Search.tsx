import { useRef, useState, type FormEvent } from "react";
import {
  openFile,
  search,
  type Folder,
  type Hit,
  type Mode,
  type Query,
  type SearchResults,
} from "./api";
import { Answer } from "./Answer";
import { daysAgo } from "./dates";
import type { Index } from "./useIndex";

type When = "any" | "7" | "30" | "365" | "custom";

interface Options {
  mode: Mode;
  type: string;
  folder: string;
  when: When;
  from: string;
  to: string;
}

const NO_FILTERS = { type: "", folder: "", when: "any", from: "", to: "" } as const;

const TYPES = [
  [".pdf", "PDF"],
  [".docx", "Word"],
  [".txt", "Text"],
  [".md", "Markdown"],
  [".jpg .jpeg .png", "Picture"],
] as const;

interface Props {
  index: Index;
  onChooseFolders: () => void;
  answersOn: boolean;
}

export function Search({ index, onChooseFolders, answersOn }: Props) {
  const [text, setText] = useState("");
  const [options, setOptions] = useState<Options>({ mode: "combined", ...NO_FILTERS });
  const [results, setResults] = useState<SearchResults | null>(null);
  const [error, setError] = useState("");
  /** The question behind the results on screen. Each search makes a new one. */
  const [asked, setAsked] = useState<Query | null>(null);
  const latest = useRef(0);
  const searched = useRef("");

  /** A removed folder can no longer be used as a filter. */
  function withoutRemovedFolder(chosen: Options): Options {
    const exists = index.folders.some((folder) => String(folder.id) === chosen.folder);
    return exists ? chosen : { ...chosen, folder: "" };
  }

  async function find(words: string, chosen: Options) {
    if (!words.trim()) return;
    searched.current = words;
    // Ignore an old answer that arrives after a newer search.
    const request = ++latest.current;
    try {
      const query = toQuery(words, withoutRemovedFolder(chosen));
      const found = await search(query);
      if (request !== latest.current) return;
      setAsked(query);
      setResults(found);
      setError("");
    } catch (problem) {
      if (request !== latest.current) return;
      setResults(null);
      setError((problem as Error).message);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void find(text, options);
  }

  /** Changing a filter updates the results of the last search straight away. */
  function change(changes: Partial<Options>) {
    const chosen = { ...options, ...changes };
    setOptions(chosen);
    void find(searched.current, chosen);
  }

  async function open(fileId: number) {
    setError("");
    try {
      await openFile(fileId);
    } catch (problem) {
      setError((problem as Error).message);
    }
  }

  // Until the first update arrives, it is not known whether there are folders.
  if (index.progress && index.folders.length === 0) {
    return (
      <section aria-label="Search" className="welcome">
        <h2>Choose what FileFinder may read</h2>
        <p>
          Pick one or more folders. FileFinder only reads them, and everything stays on this
          computer.
        </p>
        <button type="button" className="primary" onClick={onChooseFolders}>
          Choose folders
        </button>
      </section>
    );
  }

  const shown = withoutRemovedFolder(options);
  const filtered = Boolean(shown.type || shown.folder || shown.when !== "any");
  const busy = index.progress !== null && index.progress.stage !== "idle";

  return (
    <section aria-label="Search">
      <form role="search" onSubmit={submit}>
        <label htmlFor="query">What are you looking for?</label>
        <div className="row">
          <input
            id="query"
            type="search"
            autoFocus
            maxLength={500}
            placeholder="Ask a question or type a few words"
            value={text}
            onChange={(event) => setText(event.target.value)}
          />
          <button type="submit" className="primary">
            Search
          </button>
        </div>
        <Filters options={shown} folders={index.folders} onChange={change} />
      </form>

      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <p role="status">{results && describe(results, filtered, busy)}</p>
      {filtered && (
        <button type="button" onClick={() => change(NO_FILTERS)}>
          Clear filters
        </button>
      )}
      {answersOn && asked && results && results.hits.length > 0 && (
        <Answer
          key={JSON.stringify(asked)}
          query={asked}
          onOpen={(fileId) => void open(fileId)}
        />
      )}
      {results && results.hits.length > 0 && (
        <ol className="results">
          {results.hits.map((hit) => (
            <Result key={hit.file_id} hit={hit} onOpen={() => void open(hit.file_id)} />
          ))}
        </ol>
      )}
    </section>
  );
}

interface FilterProps {
  options: Options;
  folders: Folder[];
  onChange: (changes: Partial<Options>) => void;
}

function Filters({ options, folders, onChange }: FilterProps) {
  return (
    <div className="filters">
      <label>
        Find by
        <select
          value={options.mode}
          onChange={(event) => onChange({ mode: event.target.value as Mode })}
        >
          <option value="combined">Meaning and exact words</option>
          <option value="meaning">Meaning only</option>
          <option value="keyword">Exact words only</option>
        </select>
      </label>
      <label>
        File type
        <select value={options.type} onChange={(event) => onChange({ type: event.target.value })}>
          <option value="">Any type</option>
          {TYPES.map(([extension, name]) => (
            <option key={extension} value={extension}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <label>
        Last changed
        <select
          value={options.when}
          onChange={(event) => onChange({ when: event.target.value as When })}
        >
          <option value="any">Any time</option>
          <option value="7">Past 7 days</option>
          <option value="30">Past 30 days</option>
          <option value="365">Past year</option>
          <option value="custom">Choose dates…</option>
        </select>
      </label>
      {folders.length > 1 && (
        <label>
          Folder
          <select
            value={options.folder}
            onChange={(event) => onChange({ folder: event.target.value })}
          >
            <option value="">All folders</option>
            {folders.map((folder) => (
              <option key={folder.id} value={folder.id}>
                {folder.path}
              </option>
            ))}
          </select>
        </label>
      )}
      {options.when === "custom" && (
        <>
          <label>
            From
            <input
              type="date"
              value={options.from}
              onChange={(event) => onChange({ from: event.target.value })}
            />
          </label>
          <label>
            To
            <input
              type="date"
              value={options.to}
              onChange={(event) => onChange({ to: event.target.value })}
            />
          </label>
        </>
      )}
    </div>
  );
}

function toQuery(text: string, options: Options): Query {
  const { mode, type, folder, when, from, to } = options;
  const days = when === "any" || when === "custom" ? null : Number(when);
  return {
    text,
    mode,
    extensions: type ? type.split(" ") : [],
    folder_id: folder ? Number(folder) : null,
    modified_from: days ? daysAgo(days) : (when === "custom" && from) || null,
    modified_to: (when === "custom" && to) || null,
  };
}

function describe(results: SearchResults, filtered: boolean, busy: boolean): string {
  const { hits, all_words, used_meaning } = results;
  if (hits.length === 0) {
    const nothing = used_meaning
      ? "I couldn't find it in your files."
      : "No files contain those words.";
    if (busy) return `${nothing} Some files are still being read, so try again soon.`;
    return filtered ? `${nothing} Try clearing the filters.` : nothing;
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

function Result({ hit, onOpen }: { hit: Hit; onOpen: () => void }) {
  const changed = new Date(hit.modified_ms).toLocaleDateString(undefined, { dateStyle: "medium" });
  return (
    <li>
      <div className="result-top">
        <h2>{hit.name}</h2>
        <button type="button" aria-label={`Open file ${hit.name}`} onClick={onOpen}>
          Open file
        </button>
      </div>
      <ul className="facts">
        {hit.page !== null && <li>Page {hit.page}</li>}
        <li>{reason(hit)}</li>
        <li>Changed {changed}</li>
      </ul>
      <p className="snippet">
        {hit.snippet.map((part, index) =>
          part.match ? <mark key={index}>{part.text}</mark> : <span key={index}>{part.text}</span>,
        )}
      </p>
      <p className="note path">{hit.path}</p>
    </li>
  );
}
