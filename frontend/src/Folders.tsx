import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  addFolder,
  getFolders,
  getProblems,
  getProgress,
  pickFolder,
  removeFolder,
  startScan,
  type Folder,
  type Problem,
  type Progress,
} from "./api";

const POLL_MS = 500;

export function Folders({ canBrowse }: { canBrowse: boolean }) {
  const [folders, setFolders] = useState<Folder[]>([]);
  const [problems, setProblems] = useState<Problem[]>([]);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [path, setPath] = useState("");
  const [error, setError] = useState("");

  const refresh = useCallback(async () => {
    // Progress comes first: if it says "finished", the lists below are complete.
    const now = await getProgress();
    setFolders(await getFolders());
    setProblems(await getProblems());
    setProgress(now);
  }, []);

  /** Run something, then show the new state or a clear message. */
  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      setError("");
      try {
        await action();
        await refresh();
      } catch (problem) {
        setError((problem as Error).message);
      }
    },
    [refresh],
  );

  useEffect(() => {
    // Look now, then keep looking while files are being read.
    if (progress && !progress.scanning) return;
    // Success must not clear the message, which may be about something the user did.
    const update = () =>
      refresh().catch((problem: Error) => {
        setError(problem.message);
        // A new object makes this effect run again, so one failure is not the end.
        setProgress((old) => old && { ...old });
      });
    const timer = setTimeout(() => void update(), progress ? POLL_MS : 0);
    return () => clearTimeout(timer);
  }, [progress, refresh]);

  async function add(newPath: string) {
    await addFolder(newPath);
    setPath("");
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void run(() => add(path));
  }

  async function browse() {
    const picked = await pickFolder();
    if (picked.path) await add(picked.path);
  }

  return (
    <section aria-labelledby="folders-title">
      <h2 id="folders-title">Folders</h2>
      <p className="note">
        FileFinder reads PDF, Word (.docx), text and Markdown files. It never changes them.
      </p>
      {canBrowse && (
        <button type="button" onClick={() => void run(browse)}>
          Choose a folder…
        </button>
      )}
      <form className="row" onSubmit={submit}>
        <label htmlFor="folder-path" className="hidden">
          Full folder path
        </label>
        <input
          id="folder-path"
          placeholder={canBrowse ? "Or type the full folder path" : "Full folder path"}
          value={path}
          onChange={(event) => setPath(event.target.value)}
        />
        <button type="submit">Add</button>
      </form>
      {error && (
        <p role="alert" className="error">
          {error}
        </p>
      )}
      <ul className="folders">
        {folders.map((folder) => (
          <li key={folder.id}>
            <span className="path">
              {folder.path}
              <span className="note"> ({folder.file_count === 1 ? "1 file" : `${folder.file_count} files`})</span>
              {folder.problem && <span className="error"> {folder.problem}</span>}
            </span>
            <button
              type="button"
              aria-label={`Remove ${folder.path}`}
              title="Removes it from FileFinder only. Your files stay where they are."
              onClick={() => void run(() => removeFolder(folder.id))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      {folders.length > 0 && (
        <p className="row">
          <button
            type="button"
            disabled={progress?.scanning}
            onClick={() => void run(startScan)}
          >
            Check for changes
          </button>
          <span role="status">
            {progress?.scanning ? `Reading files: ${progress.done} of ${progress.total}` : "Up to date"}
          </span>
        </p>
      )}
      {problems.length > 0 && (
        <details>
          <summary>
            {problems.length === 1 ? "1 file needs attention" : `${problems.length} files need attention`}
          </summary>
          <ul>
            {problems.map((problem) => (
              <li key={problem.path}>
                <span className="path">{problem.path}</span>
                <br />
                {problem.message}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  );
}
