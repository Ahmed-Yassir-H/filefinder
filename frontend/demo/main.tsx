import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { App } from "../src/App";
import "../src/styles.css";
import "./demo.css";
import { questions, startDemoServer } from "./server";

startDemoServer();

/** Type a question into the real search box and press Search, as a person would. */
function ask(question: string): void {
  const views = document.querySelectorAll<HTMLButtonElement>("nav button");
  views[0]?.click();
  const box = document.querySelector<HTMLInputElement>("#query");
  if (!box) return;
  // React notices the new text only if the browser's own setter is used.
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value")?.set?.call(box, question);
  box.dispatchEvent(new Event("input", { bubbles: true }));
  setTimeout(() => box.form?.requestSubmit(), 0);
}

function Intro() {
  return (
    <aside aria-label="About this demo">
      <p>
        <strong>This is a demo.</strong> Every file, name and number is invented. The results were
        worked out earlier by the real app, which runs on your own computer and works offline.
      </p>
      <p id="examples">Try an example question:</p>
      <ul aria-labelledby="examples">
        {questions.map((question) => (
          <li key={question}>
            <button type="button" onClick={() => ask(question)}>
              {question}
            </button>
          </li>
        ))}
      </ul>
    </aside>
  );
}

function show(id: string, content: React.ReactNode): void {
  const place = document.getElementById(id);
  if (!place) throw new Error(`The page is missing #${id}.`);
  createRoot(place).render(<StrictMode>{content}</StrictMode>);
}

show("intro", <Intro />);
show("root", <App />);
