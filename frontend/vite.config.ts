/// <reference types="vitest" />
import { defineConfig, type Plugin } from "vite";
import react from "@vitejs/plugin-react-swc";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath, URL } from "node:url";
import { createRequire } from "node:module";

/**
 * Always resolve the real filesystem path.
 * The frontend lives behind a D:→E: junction; without realpath, Vite serves
 * the same node_modules via both D: and /@fs/E: which duplicates React and
 * serves raw CJS (prop-types) without an ESM default export → blank page.
 */
const configDir = fileURLToPath(new URL(".", import.meta.url));
const rootDir = fs.realpathSync.native(configDir);
const require = createRequire(import.meta.url);

/** Load KEY=VALUE from repo-root .env into process.env (no override of existing). */
function loadRootDotEnv(): void {
  const envPath = path.join(rootDir, "..", ".env");
  if (!fs.existsSync(envPath)) return;
  for (const line of fs.readFileSync(envPath, "utf8").split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith("#")) continue;
    const eq = trimmed.indexOf("=");
    if (eq <= 0) continue;
    const key = trimmed.slice(0, eq).trim();
    let val = trimmed.slice(eq + 1).trim();
    if (
      (val.startsWith('"') && val.endsWith('"')) ||
      (val.startsWith("'") && val.endsWith("'"))
    ) {
      val = val.slice(1, -1);
    }
    if (key && process.env[key] === undefined) process.env[key] = val;
  }
}

loadRootDotEnv();

/**
 * Must match `python -m backend.run` (API_PORT → PORT → 8000).
 * Override with API_PORT or VITE_API_PROXY_TARGET in repo-root .env.
 */
function resolveApiProxyTarget(): string {
  const explicit = (process.env.VITE_API_PROXY_TARGET || "").trim();
  if (explicit) return explicit.replace(/\/$/, "");
  const port = String(process.env.API_PORT || process.env.PORT || "8000").trim();
  return `http://127.0.0.1:${port}`;
}

const API_PROXY_TARGET = resolveApiProxyTarget();

const CJS_INTEROP = ["prop-types", "react-is", "hoist-non-react-statics"] as const;

function pkg(name: string) {
  return fs.realpathSync.native(path.dirname(require.resolve(`${name}/package.json`)));
}

/**
 * Keep critical CJS packages on the optimized-deps path forever.
 * If a request still hits raw /@fs/.../prop-types, rewrite to the prebundle.
 */
function cjsInteropGuard(): Plugin {
  const optimized = new Map(
    CJS_INTEROP.map((name) => [name, `/node_modules/.vite/deps/${name}.js`]),
  );

  return {
    name: "tibaerp-cjs-interop-guard",
    enforce: "pre",
    config() {
      return {
        optimizeDeps: {
          include: [...CJS_INTEROP],
          needsInterop: [...CJS_INTEROP],
        },
      };
    },
    configureServer(server) {
      server.middlewares.use((req, _res, next) => {
        const url = req.url ?? "";
        if (!url.includes("/@fs/") && !url.includes("/node_modules/prop-types/")) {
          return next();
        }
        for (const [name, dest] of optimized) {
          const needle = `/node_modules/${name}/`;
          if (url.includes(needle) || url.includes(needle.replace(/\//g, "\\"))) {
            // Only rewrite the bare package entry, not nested files we don't prebundle.
            if (
              url.includes(`${needle}index.js`) ||
              url.includes(`${needle}prop-types.js`) ||
              /\/node_modules\/prop-types\/index\.js/.test(url) ||
              /\/node_modules\/react-is\/index\.js/.test(url) ||
              /\/node_modules\/hoist-non-react-statics\/dist\//.test(url)
            ) {
              const q = url.includes("?") ? url.slice(url.indexOf("?")) : "";
              req.url = `${dest}${q}`;
              break;
            }
          }
        }
        next();
      });
    },
  };
}

export default defineConfig({
  root: rootDir,
  cacheDir: path.join(rootDir, "node_modules", ".vite"),
  plugins: [cjsInteropGuard(), react()],
  resolve: {
    // Single instance across junction / real path.
    dedupe: ["react", "react-dom", "prop-types", "react-is", "@emotion/react", "@emotion/styled"],
    alias: {
      "@": path.join(rootDir, "src"),
      react: pkg("react"),
      "react-dom": pkg("react-dom"),
      "react/jsx-runtime": path.join(pkg("react"), "jsx-runtime.js"),
      "react/jsx-dev-runtime": path.join(pkg("react"), "jsx-dev-runtime.js"),
      "prop-types": path.join(pkg("prop-types"), "index.js"),
      "react-is": path.join(pkg("react-is"), "index.js"),
    },
  },
  optimizeDeps: {
    include: [
      "react",
      "react-dom",
      "react/jsx-runtime",
      "react/jsx-dev-runtime",
      "react-dom/client",
      "react-router-dom",
      "zustand",
      "axios",
      "@mui/material",
      "@mui/material/styles",
      "@emotion/react",
      "@emotion/styled",
      "@tanstack/react-query",
      ...CJS_INTEROP,
      "@mui/utils",
      "@mui/system",
      // First-paint icons (landing). Deep imports must be optimized — never exclude.
      "@mui/icons-material/ExpandMore",
      "@mui/icons-material/QueryStatsOutlined",
      "@mui/icons-material/Inventory2Outlined",
      "@mui/icons-material/ReceiptLongOutlined",
      "@mui/icons-material/PointOfSale",
      "@mui/icons-material/AccountBalanceOutlined",
      "@mui/icons-material/GroupsOutlined",
      "@mui/icons-material/Menu",
      "@mui/icons-material/Close",
    ],
    needsInterop: [...CJS_INTEROP],
    esbuildOptions: {
      mainFields: ["module", "main"],
    },
  },
  test: {
    globals: true,
    environment: "node",
  },
  server: {
    port: 5173,
    // Bind all interfaces so phones/PCs on the LAN can open the app.
    host: true,
    strictPort: true,
    warmup: {
      clientFiles: [
        "./src/main.tsx",
        "./src/routes/index.tsx",
        "./src/pages/LandingPage.tsx",
        "./src/pages/LoginPage.tsx",
        "./src/layouts/AppLayout.tsx",
        "./src/routes/ProtectedRoute.tsx",
      ],
    },
    fs: {
      // Only the real path — prevents dual D:/E: module graphs.
      allow: [rootDir, path.join(rootDir, "..")],
      strict: true,
    },
    proxy: {
      // Browser calls /api on the Vite host; Vite proxies to local API.
      // Target follows API_PORT (same default as `python -m backend.run`: 8000).
      "/api": { target: API_PROXY_TARGET, changeOrigin: true },
    },
  },
});
