import { useEffect, useRef, useState } from "react";
import { askForAnswer, stopAnswer, type Query, type Statement } from "./api";

type State =
  | { step: "ready" }
  | { step: "writing" }
  | { step: "done"; statements: Statement[] }
  | { step: "failed"; message: string };

interface Props {
  query: Query;
  onOpen: (fileId: number) => void;
}

/** An optional answer written by the AI model on this computer. */
export function Answer({ query, onOpen }: Props) {
  const [state, setState] = useState<State>({ step: "ready" });
  const request = useRef(0);
  const writing = useRef(false);

  // Leaving this question also stops the work on its answer.
  useEffect(
    () => () => {
      if (writing.current) void stopAnswer().catch(() => {});
    },
    [],
  );

  async function ask() {
    const mine = ++request.current;
    writing.current = true;
    setState({ step: "writing" });
    try {
      const { statements } = await askForAnswer(query);
      if (mine === request.current) setState({ step: "done", statements });
    } catch (problem) {
      if (mine === request.current) {
        setState({ step: "failed", message: (problem as Error).message });
      }
    } finally {
      if (mine === request.current) writing.current = false;
    }
  }

  function stop() {
    request.current++;
    writing.current = false;
    setState({ step: "ready" });
    void stopAnswer().catch(() => {});
  }

  return (
    <section aria-label="AI answer" className="answer">
      {state.step === "ready" && (
        <button type="button" onClick={() => void ask()}>
          Write an AI answer
        </button>
      )}
      {state.step === "writing" && (
        <div className="row">
          <span role="status">Reading the best matches. This can take a minute…</span>
          <button type="button" onClick={stop}>
            Stop
          </button>
        </div>
      )}
      {state.step === "failed" && (
        <>
          <p role="alert" className="error">
            {state.message}
          </p>
          <button type="button" onClick={() => void ask()}>
            Try again
          </button>
        </>
      )}
      {state.step === "done" && <Statements statements={state.statements} onOpen={onOpen} />}
    </section>
  );
}

/** Ignores capitals, spacing and punctuation, to notice an answer that is only the quote. */
function plain(text: string): string {
  return text.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
}

function Statements({ statements, onOpen }: { statements: Statement[] } & Pick<Props, "onOpen">) {
  if (statements.length === 0) {
    return <p role="status">I couldn't find it. No passage clearly answers this question.</p>;
  }
  return (
    <>
      <h2>AI answer</h2>
      <ul>
        {statements.map((statement) => (
          <li key={statement.text}>
            <p className="answer-text">{statement.text}</p>
            {plain(statement.quote) !== plain(statement.text) && (
              <blockquote>{statement.quote}</blockquote>
            )}
            <button type="button" onClick={() => onOpen(statement.file_id)}>
              Open {statement.name}
              {statement.page !== null && `, page ${statement.page}`}
            </button>
          </li>
        ))}
      </ul>
      <p className="note">Written by a small AI model, which can be wrong. Check the source.</p>
    </>
  );
}
