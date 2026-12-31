import { useRef, useState, type FormEvent } from "react";
import {
  addFolder,
  deleteAllData,
  pickFolder,
  removeFolder,
  startScan,
  type Problem,
  type Theme,
} from "./api";
import type { Index } from "./useIndex";

interface Props {
  index: Index;
  canBrowse: boolean;
  theme: Theme;
  version: string;
  onThemeChange: (theme: Theme) => void;
  onDeleted: () => void;
}

export function Settings(props: Props) {
  const { index, canBrowse, theme, version, onThemeChange, onDeleted } = props;
  const { progress, problems } = index;
  return (
    <>
      <Folders index={index} canBrowse={canBrowse} />
      {progress?.meaning === "not_installed" && (
        <p>Finding files by meaning is off, because its model is not installed. Exact words work.</p>
      )}
      {progress?.meaning === "failed" && (
        <p className="error">The model for finding files by meaning did not work. Exact words work.</p>
      )}
      {problems.length > 0 && <Problems problems={problems} />}
      <section aria-labelledby="appearance-title">
        <h2 id="appearance-title">Appearance</h2>
        <label className="field">
          Colours
          <select value={theme} onChange={(event) => onThemeChange(event.target.value as Theme)}>
            <option value="system">Same as this computer</option>
            <option value="light">Light</option>
            <option value="dark">Dark</option>
          </select>
        </label>
      </section>
      <DeleteData index={index} onDeleted={onDeleted} />
      <footer>Version {version}</footer>
    </>
  );
}

function Folders({ index, canBrowse }: { index: Index; canBrowse: boolean }) {
  const { folders, progress, error, run } = index;
  const [path, setPath] = useState("");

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
        FileFinder reads PDF, Word (.docx), text and Markdown files, and notices when they change.
        It never changes them.
      </p>
      {canBrowse && (
        <button type="button" className="primary" onClick={() => void run(browse)}>
          Choose a folder…
        </button>
      )}
      <form onSubmit={submit}>
        <label htmlFor="folder-path">{canBrowse ? "Or type the full path" : "Full folder path"}</label>
        <div className="row">
          <input id="folder-path" value={path} onChange={(event) => setPath(event.target.value)} />
          <button type="submit">Add</button>
        </div>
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
              <span className="note"> ({count(folder.file_count)})</span>
              {folder.problem && <span className="error"> {folder.problem}</span>}
            </span>
            <button
              type="button"
              aria-label={`Remove ${folder.path}`}
              onClick={() => void run(() => removeFolder(folder.id))}
            >
              Remove
            </button>
          </li>
        ))}
      </ul>
      {folders.length > 0 && (
        <>
          <p className="note">
            Removing a folder makes FileFinder forget it. Your files stay where they are.
          </p>
          <button
            type="button"
            disabled={progress !== null && (progress.stage !== "idle" || progress.paused)}
            onClick={() => void run(startScan)}
          >
            Check for changes now
          </button>
        </>
      )}
    </section>
  );
}

function count(files: number): string {
  return files === 1 ? "1 file" : `${files} files`;
}

function Problems({ problems }: { problems: Problem[] }) {
  return (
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
  );
}

function DeleteData({ index, onDeleted }: { index: Index; onDeleted: () => void }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const [message, setMessage] = useState("");

  async function confirm() {
    dialog.current?.close();
    await index.run(async () => {
      await deleteAllData();
      setMessage("All app data was deleted. Your own files were not touched.");
      onDeleted();
    });
  }

  return (
    <section aria-labelledby="delete-title">
      <h2 id="delete-title">Delete all app data</h2>
      <p className="note">
        Deletes the search index, your list of folders and your settings. Your own files are never
        touched.
      </p>
      <button type="button" className="danger" onClick={() => dialog.current?.showModal()}>
        Delete all app data…
      </button>
      <p role="status">{message}</p>
      <dialog ref={dialog} aria-labelledby="confirm-title">
        <h2 id="confirm-title">Delete all app data?</h2>
        <p>
          FileFinder will forget everything it has read. This cannot be undone, but you can add your
          folders again. Your own files stay exactly as they are.
        </p>
        <div className="row">
          <button type="button" autoFocus onClick={() => dialog.current?.close()}>
            Keep data
          </button>
          <button type="button" className="danger" onClick={() => void confirm()}>
            Delete app data
          </button>
        </div>
      </dialog>
    </section>
  );
}
