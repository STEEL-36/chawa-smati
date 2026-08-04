/**
 * Durable Vite launcher for TibaERP.
 * - Resolves D:→E: junctions to the real path (avoids duplicate React / blank page)
 * - Heals a corrupt node_modules/.vite cache before start
 * - Always binds 0.0.0.0:5173 (LAN + localhost); override with HOST=
 */
import { spawn } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = fs.realpathSync.native(path.join(scriptDir, ".."));
process.chdir(frontendRoot);

const viteCache = path.join(frontendRoot, "node_modules", ".vite");
const depsDir = path.join(viteCache, "deps");
const metadata = path.join(depsDir, "_metadata.json");

/** Markers that must exist together once the cache has been written. */
const REQUIRED_AFTER_OPTIMIZE = [
  "prop-types.js",
  "react.js",
  "react-dom.js",
  "react_jsx-runtime.js",
];

function healCorruptCache() {
  if (!fs.existsSync(metadata)) return;
  const missing = REQUIRED_AFTER_OPTIMIZE.filter(
    (f) => !fs.existsSync(path.join(depsDir, f)),
  );
  if (missing.length === 0) return;
  console.warn(
    `[tibaerp] Corrupt Vite cache (missing ${missing.join(", ")}). Clearing ${viteCache}`,
  );
  fs.rmSync(viteCache, { recursive: true, force: true });
}

healCorruptCache();

/** Load repo-root .env so API_PORT matches `python -m backend.run`. */
function loadRootDotEnv() {
  const envPath = path.join(frontendRoot, "..", ".env");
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

const viteBin = path.join(frontendRoot, "node_modules", "vite", "bin", "vite.js");
if (!fs.existsSync(viteBin)) {
  console.error("[tibaerp] vite is not installed. Run: npm install");
  process.exit(1);
}

const host = process.env.VITE_DEV_HOST || process.env.HOST || "0.0.0.0";
const port = process.env.VITE_DEV_PORT || "5173";
const apiPort = process.env.API_PORT || process.env.PORT || "8000";
const apiProxy =
  (process.env.VITE_API_PROXY_TARGET || "").trim() ||
  `http://127.0.0.1:${apiPort}`;
const extra = process.argv.slice(2);
const args = [viteBin, "--host", host, "--port", port, "--strictPort", ...extra];

console.log(`[tibaerp] frontend root: ${frontendRoot}`);
console.log(`[tibaerp] listening on http://${host}:${port}/`);
console.log(`[tibaerp] API proxy → ${apiProxy} (set API_PORT to match backend.run)`);

const child = spawn(process.execPath, args, {
  cwd: frontendRoot,
  stdio: "inherit",
  env: {
    ...process.env,
    // Keep Vite from resolving across the junction under a second drive letter.
    VITE_CJS_IGNORE_WARNING: "true",
  },
});

child.on("exit", (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  process.exit(code ?? 1);
});
