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

const viteBin = path.join(frontendRoot, "node_modules", "vite", "bin", "vite.js");
if (!fs.existsSync(viteBin)) {
  console.error("[tibaerp] vite is not installed. Run: npm install");
  process.exit(1);
}

const host = process.env.VITE_DEV_HOST || process.env.HOST || "0.0.0.0";
const port = process.env.VITE_DEV_PORT || "5173";
const extra = process.argv.slice(2);
const args = [viteBin, "--host", host, "--port", port, "--strictPort", ...extra];

console.log(`[tibaerp] frontend root: ${frontendRoot}`);
console.log(`[tibaerp] listening on http://${host}:${port}/`);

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
