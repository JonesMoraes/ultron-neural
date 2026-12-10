import { defineConfig } from "vite";

export default defineConfig({
  base: "./",
  server: {
    port: 5173,
  },
  build: {
    outDir: "dist",
    rollupOptions: {
      input: {
        desktop: "index.html",
        android: "android.html",
      },
      output: {
        manualChunks(id) {
          if (id.includes("/node_modules/three/")) return "vendor-three";
          if (id.includes("/src/settings") || id.includes("/src/second-brain.js") || id.includes("/src/provider-key-bank.js") || id.includes("/src/integration-management.js") || id.includes("/src/marketplace.js") || id.includes("/src/installed-skills.js") || id.includes("/src/ultron-remote-panel.js")) {
            return "settings-panel";
          }
          if (id.includes("/src/action-effects.ts") || id.includes("/src/holographic-workspace.ts") || id.includes("/src/particle-projections.ts")) {
            return "visual-effects";
          }
        },
      },
    },
  },
});
