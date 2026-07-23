/**
 * Capture the real React mobile dashboard into landing/hero_phone.png
 * Usage: node scripts/capture_mobile_dashboard.mjs
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import puppeteer from "puppeteer-core";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const frontendRoot = path.resolve(__dirname, "..");
const authPath = path.join(frontendRoot, "public", "landing", "_auth.json");
const outPath = path.join(frontendRoot, "public", "landing", "hero_phone.png");

const chromeCandidates = [
  process.env.CHROME_PATH,
  "C:\\\\Program Files\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  "C:\\\\Program Files (x86)\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe",
  `${process.env.LOCALAPPDATA}\\\\Google\\\\Chrome\\\\Application\\\\chrome.exe`,
].filter(Boolean);

const executablePath = chromeCandidates.find((p) => fs.existsSync(p));
if (!executablePath) {
  console.error("Chrome not found");
  process.exit(1);
}
if (!fs.existsSync(authPath)) {
  console.error("Missing public/landing/_auth.json — run impersonation first");
  process.exit(1);
}

const auth = JSON.parse(fs.readFileSync(authPath, "utf8"));
const base = process.env.CAPTURE_BASE || "http://127.0.0.1:5173";

const browser = await puppeteer.launch({
  executablePath,
  headless: "new",
  args: ["--no-sandbox", "--disable-gpu", "--hide-scrollbars"],
  defaultViewport: {
    width: 390,
    height: 844,
    deviceScaleFactor: 2,
    isMobile: true,
    hasTouch: true,
  },
});

try {
  const page = await browser.newPage();
  await page.emulate({
    name: "iPhone 12",
    userAgent:
      "Mozilla/5.0 (iPhone; CPU iPhone OS 14_4 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/14.0.3 Mobile/15E148 Safari/604.1",
    viewport: {
      width: 390,
      height: 844,
      deviceScaleFactor: 2,
      isMobile: true,
      hasTouch: true,
      isLandscape: false,
    },
  });

  await page.goto(base + "/", { waitUntil: "domcontentloaded", timeout: 60000 });
  await page.evaluate((a) => {
    localStorage.setItem("access_token", a.access_token);
    if (a.refresh_token) localStorage.setItem("refresh_token", a.refresh_token);
  }, auth);

  await page.goto(base + "/app/dashboard", { waitUntil: "networkidle2", timeout: 90000 });
  // Wait for dashboard content (not just spinner)
  await page.waitForFunction(
    () => {
      const t = document.body?.innerText || "";
      return t.includes("Dashboard") || t.includes("Revenue") || t.includes("Net margin");
    },
    { timeout: 45000 },
  );
  await new Promise((r) => setTimeout(r, 1500));

  // Hide cookie/boot noise if any
  await page.screenshot({
    path: outPath,
    type: "png",
    clip: { x: 0, y: 0, width: 390, height: 844 },
  });
  console.log("wrote", outPath, fs.statSync(outPath).size);
} finally {
  await browser.close();
}
