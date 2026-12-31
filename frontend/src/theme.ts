import { useEffect } from "react";
import type { Theme } from "./api";

/** Applies the chosen theme, or follows the computer's setting while it changes. */
export function useTheme(choice: Theme): void {
  useEffect(() => {
    const dark = window.matchMedia("(prefers-color-scheme: dark)");
    const apply = () => {
      const theme = choice === "system" ? (dark.matches ? "dark" : "light") : choice;
      document.documentElement.dataset.theme = theme;
    };
    apply();
    dark.addEventListener("change", apply);
    return () => dark.removeEventListener("change", apply);
  }, [choice]);
}
