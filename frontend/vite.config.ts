import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig } from "vite";

const pkg = JSON.parse(readFileSync(resolve(__dirname, "package.json"), "utf-8")) as { version: string };

export default defineConfig({
  plugins: [svelte()],
  define: { __WAIDTRACK_VERSION__: JSON.stringify(pkg.version) },
  // API-Server beim Entwickeln (WAIDTRACK_INSECURE_COOKIES=1 waidtrack serve)
  server: { proxy: { "/api": "http://127.0.0.1:8080" } },
  css: { preprocessorOptions: { scss: { quietDeps: true } } },
  build: {
    outDir: "../waidtrack/web/dist",
    emptyOutDir: true,
    // Schriften nicht als data:-URL einbetten
    assetsInlineLimit: 0,
    chunkSizeWarningLimit: 700,
  },
});
