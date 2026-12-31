import { useEffect, useState } from "react";
import { getHealth } from "./api";

type Status =
  | { state: "checking" }
  | { state: "ready"; version: string }
  | { state: "failed" };

export function App() {
  const [status, setStatus] = useState<Status>({ state: "checking" });

  useEffect(() => {
    const controller = new AbortController();
    getHealth(controller.signal)
      .then(({ version }) => setStatus({ state: "ready", version }))
      .catch(() => {
        if (!controller.signal.aborted) setStatus({ state: "failed" });
      });
    return () => controller.abort();
  }, []);

  return (
    <main>
      <h1>FileFinder</h1>
      <p>Find your files by what they say, not what they are called.</p>
      <p role="status" className={`status ${status.state}`}>
        {status.state === "checking" && "Starting…"}
        {status.state === "ready" && `Ready. Version ${status.version}`}
        {status.state === "failed" &&
          "FileFinder could not connect. Close this window and open the app again."}
      </p>
      <p className="note">Search is not built yet. It arrives in the next milestone.</p>
    </main>
  );
}
