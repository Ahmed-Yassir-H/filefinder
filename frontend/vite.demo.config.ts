import { cpSync } from "node:fs";
import path from "node:path";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const here = import.meta.dirname;
const output = path.join(here, "dist-demo");

/** Adds the fake files, so that "Open file" works in the demo. */
function copySamples() {
  return {
    name: "copy-samples",
    closeBundle() {
      cpSync(path.join(here, "../samples"), path.join(output, "files"), { recursive: true });
      cpSync(path.join(here, "../installer/icon.png"), path.join(output, "icon.png"));
    },
  };
}

export default defineConfig({
  root: path.join(here, "demo"),
  // Relative addresses work in any folder of a website.
  base: "./",
  plugins: [react(), copySamples()],
  build: { outDir: output, emptyOutDir: true },
  preview: { host: "127.0.0.1", port: 4173, strictPort: true },
});
