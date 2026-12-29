// The two still pictures: what people see when somebody posts the link, and the one in the README.
//   CHROME=… node film/pictures.mjs
import fs from "fs";
import { launch, open, ROOT } from "./stage.mjs";
import { scenes, sky } from "./story.mjs";

const { first } = scenes, all = JSON.parse(fs.readFileSync(new URL("runs/sky.json", import.meta.url), "utf8")), browser = await launch();
const still = (page) => page.evaluate(() => { // the clock stands still until go() moves it
  let t = 0;
  wise.time.now = () => t; wise.time.jobs.length = 0;
  for (const g of wise.groups.values()) g.born = -1e9;
  for (const m of wise.crew) m.x = null;
  window.go = (ms) => { for (const end = t + ms; t < end; ) { t += 16; wise.frame(); } };
  go(50);
});

async function card() {
  const page = await open(browser, { sky: all }, 960, 504, 1.25);
  await still(page);
  await page.evaluate(() => {
    const css = document.createElement("style"), title = document.createElement("div");
    css.textContent = `header,#ask{display:none} #captions span,.group .name,#veil{display:none} #title{position:fixed;z-index:4;left:0;right:0;bottom:24px;text-align:center}
      #title b{display:block;font:700 52px/1 Alegreya,serif} #title span{display:block;margin-top:9px;font-size:21px;color:var(--soft)}`;
    title.id = "title"; title.innerHTML = "<b>Three Wise Machines</b><span>They only bring back what they can prove.</span>";
    document.head.append(css); document.body.append(title);
    wise.room.target.top = 20; wise.room.target.h = wise.room.base - 20 - 124;
    // small in somebody's feed: a few big constellations say more than all of them, so the camera goes to where most of them hang
    const all = [...wise.groups.values()].filter((g) => g.facts.length > 5).map((g) => g.record), near = (r) => all.filter((o) => Math.abs(o.x - r.x) < 420 && Math.abs(o.y - r.y) < 130).length;
    const middle = all.reduce((best, r) => (near(r) > near(best) ? r : best));
    wise.lookAt(middle.x, middle.y, 1, 0); go(1750);
  });
  await page.screenshot({ path: `${ROOT}/page/card.png` });
}

async function readme() {
  const page = await open(browser, { sky: all, runs: { [first.id]: first.events } }, 1440, 860, 1.25);
  await still(page);
  await page.evaluate((id) => { wise.show(id, true); go(2600); document.querySelector("#sheet .close").style.visibility = "hidden"; }, first.id);
  await page.screenshot({ path: `${ROOT}/docs/page.png` });
}

await Promise.all([card(), readme()]);
await browser.close();
