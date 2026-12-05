import { defineConfig } from "vite";

// Static site, built into ../docs for GitHub Pages. ../docs also holds the fictional filings and peer pages,
// so the build must not empty it (docs/ also holds the notice pages).
export default defineConfig({
  base: "./",
  build: { outDir: "../docs", emptyOutDir: false, target: "es2022", rollupOptions: { input: { main: "index.html" } } },
});
