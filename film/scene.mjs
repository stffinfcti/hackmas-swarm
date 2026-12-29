// Runs inside the page. Everything that will happen is put on one time line, and film.step() walks along it.
export default function ({ scenes, end, tell }) {
  const { crew, groups, room, time } = wise, $ = (s) => document.querySelector(s);
  let t = 0, sorted = 0;
  time.now = () => t;
  time.jobs.length = 0;

  const add = (tag, id, html = "") => { const el = document.createElement(tag); el.id = id; el.innerHTML = html; document.body.append(el); return el; };
  const line = add("p", "line"), card = add("div", "card", `<b>${end[0]}</b><span>${end[1]}</span>`);
  add("style", "film", `header{display:none}
    #line{position:fixed;z-index:4;left:34px;top:20px;color:#fff;font:600 40px/1.09 Alegreya,serif;letter-spacing:-.003em;white-space:pre-line;pointer-events:none}
    #question{caret-color:transparent} #hint{visibility:hidden} .knows #hint{visibility:visible} .close{visibility:hidden}
    #card{position:fixed;z-index:4;left:0;right:0;bottom:46px;text-align:center;opacity:0;pointer-events:none}
    #card b{display:block;font:700 42px/1.1 Alegreya,serif} #card span{display:block;margin-top:8px;font-size:22px;color:var(--soft)}`);

  const ease = (p) => (p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p));
  const plan = [], says = [], button = $("#ask .line button"), box = $("#question"), sheet = $("#sheet");
  const at = (s, job) => plan.push([s * 1000, job]);

  const film = (window.film = {
    length: 0, ending: Infinity, scenes, at,
    say: (from, to, words) => says.push({ from: from * 1000, to: to * 1000, words }),
    type(from, text, each = 0.05) { for (let i = 1; i <= text.length; i++) at(from + i * each, () => (box.value = text.slice(0, i))); return from + text.length * each; },
    press(s) { at(s, () => (button.style.background = "#3a5f98")); at(s + 0.16, () => { button.style.background = ""; box.value = ""; }); return s + 0.16; },
    wake: (s, run) => crew.forEach((m) => at(s + run.woke[m.who] / 1000, () => { m.state = "awake"; m.jump = t; wise.say(m.who, `awake in ${(run.woke[m.who] / 1000).toFixed(1)} s`); })),
    send(s, run) { at(s, () => { wise.begin(run.question, run.id); wise.play(run.events); }); return s + run.events[run.events.length - 1].t / 1000 + 0.05; },
    moment(run, sent, test) { const e = run.events.find(test); return e && sent + e.t / 1000; }, // when something happened in a run
    scroll(from, to, px) { let start = 0; for (let s = from; s <= to + 0.001; s += 1 / 30) { const p = ease((s - from) / (to - from)); at(s, () => { if (!p) start = sheet.scrollTop; sheet.scrollTop = start + px * p; }); } },
    knows: (s, notes) => at(s, () => { wise.remember(notes); document.body.classList.toggle("knows", !!notes.length); }),
    back: (s, wait = 1500) => at(s, () => { $("#sheet .close").click(); wise.overview(wait); }),
    sleep: (s) => crew.forEach((m) => at(s, () => { m.state = "asleep"; wise.say(m.who, "asleep"); })),

    step(to) {
      t = to;
      if (sorted !== plan.length) plan.sort((a, b) => a[0] - b[0]);
      while (plan.length && plan[0][0] <= t) plan.shift()[1]();
      sorted = plan.length;
      const now = says.find((x) => t >= x.from && t < x.to);
      if (now && line.textContent !== now.words) line.textContent = now.words;
      line.style.opacity = now ? Math.min(ease((t - now.from) / 260), ease((now.to - t) / 200)) : 0;
      if (now) line.style.transform = `translateY(${((1 - ease((t - now.from) / 320)) * 7).toFixed(2)}px)`;
      $("#ask").style.opacity = 1 - ease((t / 1000 - film.ending) / 0.7);
      card.style.opacity = ease((t / 1000 - film.ending - 0.35) / 0.7);
      room.target.top = 112; room.target.h = room.base - 112 - 142; // the words need the top of the sky
      wise.frame();
    },
  });

  for (const g of groups.values()) g.born = -1e9; // the sky is already there when the film begins
  for (const m of crew) m.x = null;
  wise.overview(0);
  eval(`(${tell.startsWith("function") ? tell : "function " + tell})`)(film);
}
