import { useEffect, useState } from "react";
import { getHealth, type Health } from "./api";
import { Folders } from "./Folders";
import { Search } from "./Search";

type Status = { state: "checking" } | { state: "ready"; health: Health } | { state: "failed" };

export function App() {
  const [status, setStatus] = useState<Status>({ state: "checking" });

  useEffect(() => {
    let active = true;
    getHealth()
      .then((health) => active && setStatus({ state: "ready", health }))
      .catch(() => active && setStatus({ state: "failed" }));
    return () => {
      active = false;
    };
  }, []);

  return (
    <main>
      <h1>FileFinder</h1>
      {status.state === "checking" && <p role="status">Starting…</p>}
      {status.state === "failed" && (
        <p role="alert" className="error">
          FileFinder could not connect. Close this window and open the app again.
        </p>
      )}
      {status.state === "ready" && (
        <>
          <Search />
          <Folders canBrowse={status.health.can_browse} />
          <footer>Version {status.health.version}</footer>
        </>
      )}
    </main>
  );
}
