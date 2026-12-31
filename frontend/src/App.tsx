import { useEffect, useState } from "react";
import {
  getAnswerSettings,
  getHealth,
  setAnswers,
  setTheme as saveTheme,
  type AnswerSettings,
  type Health,
  type Theme,
} from "./api";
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
  const [answers, setAnswerSettings] = useState<AnswerSettings>({ enabled: false, state: null });
  const index = useIndex();

  // Look again on each visit to the settings, as Ollama may have been started since.
  useEffect(() => {
    let active = true;
    getAnswerSettings()
      .then((settings) => active && setAnswerSettings(settings))
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [view, timesDeleted]);

  function changeAnswers(enabled: boolean) {
    // Show the choice at once, because looking for Ollama can take a few seconds.
    setAnswerSettings({ enabled, state: null });
    void index.run(async () => {
      try {
        await setAnswers(enabled);
      } finally {
        setAnswerSettings(await getAnswerSettings());
      }
    });
  }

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
        {health.index_was_reset && (
          <p role="alert" className="error">
            The search index was damaged, so FileFinder made a new, empty one. Your own files are fine.
            Please add your folders again.
          </p>
        )}
        {/* Both stay on the page, so results are still there after a visit to settings. */}
        <div hidden={view !== "search"}>
          <Search
            key={timesDeleted}
            index={index}
            onChooseFolders={() => setView("settings")}
            answersOn={answers.enabled && answers.state === "ready"}
          />
        </div>
        <div hidden={view !== "settings"}>
          <Settings
            index={index}
            canBrowse={health.can_browse}
            theme={theme}
            version={health.version}
            onThemeChange={changeTheme}
            answers={answers}
            onAnswersChange={changeAnswers}
            onDeleted={forgetEverything}
          />
        </div>
      </main>
    </>
  );
}
