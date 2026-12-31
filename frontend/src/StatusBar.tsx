import { pause, resume, type Progress } from "./api";
import type { Index } from "./useIndex";

export function StatusBar({ index }: { index: Index }) {
  const { folders, progress, run } = index;
  if (!progress || folders.length === 0) return null;
  const working = progress.stage !== "idle";
  return (
    <div className="status-bar">
      <span role="status">{describe(progress)}</span>
      {working && progress.total > 0 && (
        <progress aria-label="Indexing progress" value={progress.done} max={progress.total} />
      )}
      <button type="button" onClick={() => void run(progress.paused ? resume : pause)}>
        {progress.paused ? "Resume" : "Pause"}
      </button>
    </div>
  );
}

function describe({ stage, done, total, paused }: Progress): string {
  if (paused) return "Paused. Changes to your files are not picked up.";
  if (stage === "reading") {
    return total ? `Reading files: ${done} of ${total}` : "Checking your folders…";
  }
  if (stage === "meanings") {
    return `Working out meanings: ${done} of ${total} passages. You can already search.`;
  }
  return "Up to date";
}
