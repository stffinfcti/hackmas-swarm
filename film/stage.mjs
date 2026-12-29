// The page in a browser without a window and without a server: its own files and the kept runs come straight from the disk.
import puppeteer from "puppeteer-core";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

export const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const KIND = { ".js": "text/javascript", ".css": "text/css", ".html": "text/html", ".svg": "image/svg+xml", ".woff2": "font/woff2" };

export function launch() {
  if (!process.env.CHROME) throw new Error("Say where Chrome is: CHROME=/path/to/chrome node film/…");
  return puppeteer.launch({ executablePath: process.env.CHROME, headless: "shell", args: ["--hide-scrollbars", "--force-color-profile=srgb"] });
}

// data: { sky: [...], runs: { id: [events] } }
export async function open(browser, data, width, height, sharp) {
  const page = await browser.newPage();
  page.on("pageerror", (e) => console.log("ERROR", e.message));
  await page.setViewport({ width, height, deviceScaleFactor: sharp });
  await page.setRequestInterception(true);
  page.on("request", (r) => {
    const name = new URL(r.url()).pathname.slice(1) || "index.html", file = path.join(ROOT, "page", name), run = data.runs?.[name.replace("runs/", "")];
    if (name === "sky") return r.respond({ contentType: "application/json", body: JSON.stringify(data.sky) });
    if (run) return r.respond({ contentType: "application/json", body: run.map((e) => JSON.stringify(e)).join("\n") });
    fs.existsSync(file) ? r.respond({ contentType: KIND[path.extname(file)] || "application/octet-stream", body: fs.readFileSync(file) }) : r.respond({ status: 404, body: "{}" });
  });
  await page.goto("http://film.local/?film", { waitUntil: "networkidle0" });
  await page.evaluate(() => document.fonts.ready.then(() => 0));
  return page;
}
