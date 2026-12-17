import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173 },
  // p5.js (about 1.2 MB) is its own chunk, loaded only on the Workflow Miner page after a run.
  build: { chunkSizeWarningLimit: 1300 },
});
