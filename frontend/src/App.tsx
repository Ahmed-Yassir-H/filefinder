import { useEffect, useState } from "react";
import { getHealth, setTheme as saveTheme, type Health, type Theme } from "./api";
import { Search } from "./Search";
import { Settings } from "./Settings";
import { StatusBar } from "./StatusBar";
import { useTheme } from "./theme";
import { useIndex } from "./useIndex";

type Status = { state: "checking" } | { state: "ready"; health: Health } | { state: "failed" };

export function App() {
  const [status, setStatus] = useState<Status>({ state: "checking" });
  const [theme, setTheme] = useState<Theme>("system");
  useTheme(theme);

  useEffect(() => {
    let active = true;
    getHealth()
      .then((health) => {
        if (!active) return;
        setTheme(health.theme);
        setStatus({ state: "ready", health });
      })
      .catch(() => active && setStatus({ state: "failed" }));
    return () => {
      active = false;
    };
  }, []);

  if (status.state === "ready") return <Main health={status.health} theme={theme} setTheme={setTheme} />;
  return (
    <main>
      <h1>FileFinder</h1>
      {status.state === "checking" ? (
        <p role="status">Starting…</p>
      ) : (
        <p role="alert" className="error">
          FileFinder could not connect. Close this window and open the app again.
        </p>
      )}
    </main>
  );
}

interface MainProps {
  health: Health;
  theme: Theme;
  setTheme: (theme: Theme) => void;
}

function Main({ health, theme, setTheme }: MainProps) {
  const [view, setView] = useState<"search" | "settings">("search");
  const [timesDeleted, setTimesDeleted] = useState(0);
  const index = useIndex();

  function changeTheme(choice: Theme) {
    setTheme(choice);
    void index.run(() => saveTheme(choice));
  }

  function forgetEverything() {
    setTheme("system");
    // A new key starts the search page again, without the old question and results.
    setTimesDeleted((times) => times + 1);
  }

  return (
    <>
      <header>
        <h1>FileFinder</h1>
        <nav aria-label="Main">
          <button
            type="button"
            aria-current={view === "search" ? "page" : undefined}
            onClick={() => setView("search")}
          >
            Find files
          </button>
          <button
            type="button"
            aria-current={view === "settings" ? "page" : undefined}
            onClick={() => setView("settings")}
          >
            Folders and settings
          </button>
        </nav>
      </header>
      <StatusBar index={index} />
      <main>
        {index.lost && (
          <p role="alert" className="error">
            FileFinder stopped answering. Close this window and open the app again.
          </p>
        )}
        {/* Both stay on the page, so results are still there after a visit to settings. */}
        <div hidden={view !== "search"}>
          <Search
            key={timesDeleted}
            index={index}
            onChooseFolders={() => setView("settings")}
          />
        </div>
        <div hidden={view !== "settings"}>
          <Settings
            index={index}
            canBrowse={health.can_browse}
            theme={theme}
            version={health.version}
            onThemeChange={changeTheme}
            onDeleted={forgetEverything}
          />
        </div>
      </main>
    </>
  );
}
