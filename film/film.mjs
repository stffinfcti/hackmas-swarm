// The film is the real page with three kept questions, played at the speed they really had.
// Only the clock is turned by hand, one picture per frame.
//   CHROME=… node film/film.mjs docs/film.mp4            the whole film
//   CHROME=… node film/film.mjs some/folder 3 7.5 12     single moments, to look at
import { spawnSync } from "child_process";
import fs from "fs";
import os from "os";
import path from "path";
import { launch, open } from "./stage.mjs";
import scene from "./scene.mjs";
import * as story from "./story.mjs";

const FPS = 30, WORKERS = 5, [, , out, ...moments] = process.argv;

async function stage() {
  const browser = await launch(), page = await open(browser, { sky: story.sky }, 1280, 720, 1.5);
  await page.evaluate(scene, { scenes: story.scenes, end: story.end, tell: story.tell.toString() });
  // the page is always walked frame by frame, also up to the first frame that is wanted: then every worker sees the same film
  await page.evaluate((fps) => { let at = -1; window.turnTo = (n) => { while (at < n) film.step((++at * 1000) / fps); }; turnTo(0); }, FPS);
  const tab = await page.createCDPSession();
  const shot = async (n, file) => {
    await page.evaluate((n) => turnTo(n), n);
    fs.writeFileSync(file, Buffer.from((await tab.send("Page.captureScreenshot", { format: "png", optimizeForSpeed: true })).data, "base64"));
  };
  return { browser, shot, length: await page.evaluate(() => film.length) };
}

async function share(frames, name) { // several browsers, each with its own stretch of the film
  const per = Math.ceil(frames.length / WORKERS);
  await Promise.all(Array.from({ length: WORKERS }, async (_, w) => {
    const mine = frames.slice(w * per, (w + 1) * per);
    if (!mine.length) return;
    const { browser, shot } = await stage();
    for (const n of mine) await shot(n, name(n));
    await browser.close();
  }));
}

if (moments.length) {
  fs.mkdirSync(out, { recursive: true });
  await share(moments.map((s) => Math.round(s * FPS)).sort((a, b) => a - b), (n) => path.join(out, (n / FPS).toFixed(1).padStart(5, "0") + ".png"));
} else {
  const { browser, length } = await stage(), folder = fs.mkdtempSync(path.join(os.tmpdir(), "wise-film-"));
  await browser.close();
  await share(Array.from({ length: Math.round(length * FPS) }, (_, n) => n), (n) => path.join(folder, String(n).padStart(5, "0") + ".png"));
  // a silent sound track, because some sites refuse a film without one
  spawnSync("ffmpeg", ["-y", "-loglevel", "error", "-framerate", String(FPS), "-i", `${folder}/%05d.png`, "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest",
    "-c:v", "libx264", "-preset", "slow", "-crf", "17", "-pix_fmt", "yuv420p", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
    "-c:a", "aac", "-b:a", "64k", "-movflags", "+faststart", out], { stdio: "inherit" });
  fs.rmSync(folder, { recursive: true });
  console.log(`${out}: ${length.toFixed(1)} seconds, ${(fs.statSync(out).size / 1e6).toFixed(1)} MB`);
}
