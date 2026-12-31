import { useCallback, useEffect, useRef, useState } from "react";
import {
  getFolders,
  getProblems,
  getProgress,
  type Folder,
  type Problem,
  type Progress,
} from "./api";

const BUSY_MS = 500;
const IDLE_MS = 2000;

export interface Index {
  folders: Folder[];
  problems: Problem[];
  progress: Progress | null;
  /** True when the app's own server has stopped answering. */
  lost: boolean;
  error: string;
  /** Run something, then show the new state or a clear message. */
  run: (action: () => Promise<unknown>) => Promise<void>;
}

/** Keeps the page up to date with what the app is doing in the background. */
export function useIndex(): Index {
  const [folders, setFolders] = useState<Folder[]>([]);
  const [problems, setProblems] = useState<Problem[]>([]);
  const [progress, setProgress] = useState<Progress | null>(null);
  const [lost, setLost] = useState(false);
  const [error, setError] = useState("");
  const latest = useRef(0);

  const refresh = useCallback(async () => {
    const request = ++latest.current;
    try {
      // Progress comes first: if it says "finished", the lists below are complete.
      const now = await getProgress();
      const newFolders = await getFolders();
      const newProblems = await getProblems();
      // An answer from before a newer action or update is out of date.
      if (request !== latest.current) return;
      setFolders(newFolders);
      setProblems(newProblems);
      setProgress(now);
      setLost(false);
    } catch {
      if (request === latest.current) setLost(true);
    }
  }, []);

  const run = useCallback(
    async (action: () => Promise<unknown>) => {
      setError("");
      latest.current++;
      try {
        await action();
      } catch (problem) {
        setError((problem as Error).message);
      }
      // Also after a failure, because updates already on their way are now ignored.
      await refresh();
    },
    [refresh],
  );

  const busy = progress !== null && progress.stage !== "idle" && !progress.paused;
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const loop = async () => {
      await refresh();
      if (active) timer = setTimeout(() => void loop(), busy ? BUSY_MS : IDLE_MS);
    };
    timer = setTimeout(() => void loop(), busy ? BUSY_MS : 0);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [busy, refresh]);

  return { folders, problems, progress, lost, error, run };
}
