/* The page of the three wise machines.
   The sky is drawn from what the server knows: one group per question, one star per fact.
   There is no star up there that is not a fact, and no line that does not mean something. */
"use strict";

const $ = (selector) => document.querySelector(selector);
const NS = "http://www.w3.org/2000/svg";
const TEAM = ["Caspar", "Melchior", "Balthazar"];
const SHAPE = { Caspar: [4, 8.4, 0.36], Melchior: [5, 8, 0.42], Balthazar: [6, 7.8, 0.44] }; // points, size, depth
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

function draw(tag, about = {}, parent) {
  const it = document.createElementNS(NS, tag);
  for (const key in about) it.setAttribute(key, about[key]);
  if (parent) parent.append(it);
  return it;
}
function make(tag, about = {}, ...inside) {
  const it = document.createElement(tag);
  for (const key in about) key in it ? (it[key] = about[key]) : it.setAttribute(key, about[key]);
  it.append(...inside.filter((x) => x != null));
  return it;
}
function star(who, by = 1) {
  const [points, size, deep] = [SHAPE[who][0], SHAPE[who][1] * by, SHAPE[who][2]];
  let d = "";
  for (let i = 0; i < points * 2; i++) {
    const r = i % 2 ? size * deep : size, a = (i * Math.PI) / points - Math.PI / 2;
    d += (i ? "L" : "M") + (Math.cos(a) * r).toFixed(2) + " " + (Math.sin(a) * r).toFixed(2);
  }
  return d + "Z";
}
// the question itself: long rays up, down and sideways, short ones between
const LEAD = (() => {
  let d = "";
  for (let i = 0; i < 16; i++) {
    const r = i % 2 ? 4.2 : i % 4 ? 8.5 : 17, a = (i * Math.PI) / 8 - Math.PI / 2;
    d += (i ? "L" : "M") + (Math.cos(a) * r).toFixed(2) + " " + (Math.sin(a) * r).toFixed(2);
  }
  return d + "Z";
})();

/* ---- time ------------------------------------------------------------------------------
   Everything that moves asks this clock, so a film can be made by turning it by hand. */
const time = { now: () => performance.now(), jobs: [] };
const later = (wait, job) => time.jobs.push({ at: time.now() + wait, job });
const ease = (p) => (p < 0 ? 0 : p > 1 ? 1 : 1 - Math.pow(1 - p, 3));
const swing = (p) => (p < 0 ? 0 : p > 1 ? 1 : p * p * (3 - 2 * p));

/* ---- the sky ---------------------------------------------------------------------------- */
const scene = $("#scene"), world = $("#world"), air = $("#air");
const view = { x: 0, y: 0, k: 1, from: null };
const room = { w: 0, h: 0, open: 0, wide: true, sheet: 0 };
const groups = new Map(); // question id -> what is drawn for it
const stars = new Map(); // fact id -> {x, y, node, fact, group}
let grid, links, threads, chosen = null;

function toScreen(x, y) {
  const box = room.box;
  return [(x - view.x) * view.k + box.w / 2, (y - view.y) * view.k + box.h / 2 + box.top];
}
function lookAt(x, y, k, wait = 1400) {
  view.from = { x: view.x, y: view.y, k: view.k, at: time.now(), wait, to: { x, y, k } };
}
const close = () => Math.min(1.55, room.target.h / (room.wide ? 212 : 225)); // how near one constellation comes
function overview(wait = 1400) {
  const all = [...groups.values()];
  if (!all.length) return lookAt(0, 0, 1, wait);
  const xs = all.map((g) => g.record.x), ys = all.map((g) => g.record.y);
  const [a, b, c, d] = [Math.min(...xs) - 120, Math.max(...xs) + 120, Math.min(...ys) - 95, Math.max(...ys) + 122];
  const box = room.target, whole = Math.min(box.w / (b - a), box.h / (d - c)), k = Math.max(0.48, Math.min(1.12, room.wide ? whole : box.h / (d - c)));
  const half = box.w / 2 / k, newest = all[all.length - 1].record.x; // what does not fit begins with the newest, and the finger does the rest
  lookAt(half * 2 >= b - a ? (a + b) / 2 : Math.max(a + half, Math.min(b - half, newest)), (c + d) / 2, k, wait);
}

function drawGrid() {
  grid = draw("g", { class: "grids" }, world);
  links = draw("g", {}, world);
  threads = draw("g", {}, world);
  for (let r = 420; r <= 4200; r += 420) draw("circle", { class: "grid", cx: -300, cy: -1500, r }, grid);
  for (let i = 0; i < 24; i++) {
    const a = (i * Math.PI) / 12 + 0.06;
    draw("line", { class: "grid", x1: -300 + Math.cos(a) * 420, y1: -1500 + Math.sin(a) * 420, x2: -300 + Math.cos(a) * 4200, y2: -1500 + Math.sin(a) * 4200 }, grid);
  }
}

function addGroup(record) {
  const node = draw("g", { class: "group", tabindex: 0, role: "button", "aria-label": record.question }, world);
  draw("circle", { r: 104, cx: record.x, cy: record.y, fill: "transparent" }, node);
  const group = { record, node, lines: draw("g", {}, node), facts: [], born: time.now() };
  group.lead = draw("path", { class: "lead", d: LEAD }, node);
  group.name = draw("text", { class: "name" }, node);
  group.name.textContent = record.name;
  node.addEventListener("click", () => moved < 6 && show(record.id));
  node.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), show(record.id)));
  groups.set(record.id, group);
  for (const fact of record.facts || []) addStar(group, fact, true);
  settle(group);
  return group;
}

function addStar(group, fact, atOnce) {
  const from = fact.join ? group.facts[fact.join - 1] : null;
  const end = from ? from.fact : group.record;
  const line = draw("line", { class: "line", x1: end.x, y1: end.y, x2: fact.x, y2: fact.y }, group.lines);
  const node = draw("path", { class: "who-" + fact.who, d: star(fact.who) }, group.node);
  const it = { fact, node, line, group, born: atOnce ? -1e9 : null, size: 1 };
  group.facts.push(it);
  stars.set(fact.id, it);
  node.addEventListener("pointerenter", (e) => e.pointerType === "mouse" && tip(it));
  node.addEventListener("pointerleave", () => tip(null));
  place(it);
  return it;
}

function place(it) {
  const age = it.born === null ? 0 : ease((time.now() - it.born) / 500);
  const { x, y } = it.fact, s = age * it.size * Math.pow(view.k, -0.45) * (it.lit ? 1.7 : 1);
  it.node.setAttribute("transform", `translate(${x} ${y}) scale(${s.toFixed(3)})`);
  const l = it.line, x1 = +l.getAttribute("x1"), y1 = +l.getAttribute("y1");
  l.setAttribute("x2", (x1 + (x - x1) * age).toFixed(1));
  l.setAttribute("y2", (y1 + (y - y1) * age).toFixed(1));
}
function settle(group) {
  const { x, y } = group.record, age = ease((time.now() - group.born) / 900);
  group.lead.setAttribute("transform", `translate(${x} ${y}) scale(${(age * Math.pow(view.k, -0.45)).toFixed(3)})`);
  const up = group.facts.filter((s) => s.born !== null).map((s) => s.fact), xs = [x, ...up.map((f) => f.x)];
  const low = Math.max(y + 24, ...up.map((f) => f.y + 12)), mid = (Math.min(...xs) + Math.max(...xs)) / 2;
  const size = Math.max(12.5, Math.min(16, view.k * 20)) / 16 / view.k; // readable from any distance
  group.wide ||= group.name.getComputedTextLength();
  group.label = { x: mid, y: low + 15 * size, size, half: (group.wide / 2 + 5) * size };
  group.name.style.opacity = age;
}
// names that would touch make room for each other
function nameThem() {
  const all = [...groups.values()], labels = all.map((g) => g.label);
  for (let round = 0; round < 3; round++) for (const [i, a] of labels.entries()) for (const b of labels.slice(i + 1)) {
    const over = a.half + b.half - Math.abs(a.x - b.x);
    if (over <= 0 || Math.abs(a.y - b.y) > 15 * a.size) continue;
    const push = (a.x < b.x ? -over : over) / 2;
    a.x += push; b.x -= push;
  }
  for (const { name, label: l } of all) name.setAttribute("transform", `translate(${l.x.toFixed(1)} ${l.y.toFixed(1)}) scale(${l.size.toFixed(3)})`);
}

// a dashed line when an old fact helps with a new question, or one machine's fact sends another further
function thread(from, to, who) {
  const bend = Math.hypot(to.x - from.x, to.y - from.y) * 0.1;
  const mx = (from.x + to.x) / 2, my = (from.y + to.y) / 2 - bend;
  return draw("path", { class: who ? "borrowed by-" + who : "link", d: `M${from.x} ${from.y}Q${mx} ${my} ${to.x} ${to.y}` }, who ? threads : links);
}
// seen from afar: which questions live off older ones
function drawLinks() {
  links.replaceChildren();
  let count = 0;
  for (const { record } of groups.values()) {
    count += record.facts.length;
    const from = new Set((record.borrowed || []).map((f) => stars.get(f.id)?.group).filter(Boolean));
    for (const group of from) thread(group.record, record);
  }
  $("#legend").textContent = count ? `${count.toLocaleString("en-US")} stars, and every one is a fact they proved.` : "";
}

/* ---- the hill, and the page it grows into ------------------------------------------------- */
const goal = { open: 0 };
function measure() {
  room.w = scene.clientWidth; room.h = scene.clientHeight; room.wide = innerWidth > 820;
  room.sheet = room.wide ? Math.max(430, Math.min(600, room.w * 0.41)) : 0;
  document.documentElement.style.setProperty("--sheet", room.sheet - 44 + "px");
  const low = room.wide && room.h < 800; // a small laptop: everything moves closer together
  room.size = !room.wide ? 0.74 : low ? 0.82 : 1; // of the three
  room.base = room.h - (!room.wide ? 62 : low ? 180 : 236);
  const top = !room.wide ? (goal.open ? 78 : 104) : low ? 74 : 86;
  room.target = { w: room.w - room.sheet * goal.open, h: room.base - top - (room.wide ? 34 + 114 * room.size : 104), top };
}
function ground(x) {
  const w = room.w, wave = Math.sin((x / w) * 2.6 + 0.5) * (room.wide ? 34 : 14);
  const y = room.base - wave;
  if (!room.wide || !room.open) return y;
  const foot = w - room.sheet * room.open - 190, q = Math.max(0, Math.min(1, (x - foot) / 190));
  return y - Math.pow(q, 3.2) * (y + 60);
}
function drawHill() {
  const { w, h } = room, step = 6;
  let near = `M0 ${h}`, far = `M0 ${h}`;
  for (let x = 0; x <= w + step; x += step) {
    near += `L${x} ${ground(x).toFixed(1)}`;
    far += `L${x} ${(room.base - (room.wide ? 74 : 40) * (0.62 + 0.5 * Math.sin((x / w) * 3.4 + 4.1))).toFixed(1)}`;
  }
  $("#hill").setAttribute("d", near + `L${w + step} ${h}Z`);
  $("#far").setAttribute("d", far + `L${w + step} ${h}Z`);
}

/* ---- the three ------------------------------------------------------------------------------ */
const crew = TEAM.map((who, n) => {
  const node = draw("g", { class: "machine" }, $("#crew"));
  const line = (stroke, width) => draw("path", { fill: "none", stroke, "stroke-width": width, "stroke-linecap": "round", "stroke-linejoin": "round" }, node);
  const legs = [0, 1].map(() => [line("#0f2140", 10), line("#fff", 4.6)]);
  const body = draw("g", {}, node), ink = { stroke: "#0f2140", "stroke-width": 3, "stroke-linejoin": "round" };
  const box = (x, y, w, h, r, fill, more) => draw("rect", { x, y, width: w, height: h, rx: r, fill, ...ink, ...more }, body);
  let face, top;
  if (n === 0) { // a small all-in-one
    box(-27, -64, 54, 64, 7, "#fff"); face = box(-20, -57, 40, 32, 4, "#0f2140", { stroke: "none" });
    draw("path", { d: "M4 -13H19", ...ink, "stroke-linecap": "round" }, body); top = -64;
  } else if (n === 1) { // a tower
    box(-19, -86, 38, 86, 5, "#fff"); face = box(-13, -79, 26, 27, 3, "#0f2140", { stroke: "none" });
    draw("path", { d: "M-11 -42H11M-11 -34H11", ...ink, "stroke-linecap": "round" }, body); draw("circle", { cx: 0, cy: -16, r: 4.5, fill: "#0f2140" }, body); top = -86;
  } else { // a wide screen on its box
    box(-38, -17, 76, 17, 4, "#fff"); draw("path", { d: "M14 -8.500H28", ...ink, "stroke-linecap": "round" }, body);
    box(-31, -65, 62, 47, 7, "#fff"); face = box(-24, -58, 48, 33, 4, "#0f2140", { stroke: "none" }); top = -65;
  }
  const w = n === 1 ? 15 : 19, crown = draw("path", { d: `M${-w} ${top + 1}L${-w - 4} ${top - 19}L${-w / 2} ${top - 9}L0 ${top - 24}L${w / 2} ${top - 9}L${w + 4} ${top - 19}L${w} ${top + 1}Z`, fill: `var(--${who})`, ...ink }, body);
  const cx = +face.getAttribute("x") + face.getAttribute("width") / 2, cy = +face.getAttribute("y") + face.getAttribute("height") / 2;
  const eyes = [draw("path", { fill: "none", stroke: "#fff", "stroke-width": 3.6, "stroke-linecap": "round" }, body), draw("path", { fill: "none", stroke: "#fff", "stroke-width": 3.6, "stroke-linecap": "round" }, body)];
  const dream = draw("text", { fill: "#fff", "font-family": "Alegreya, serif", "font-style": "italic", "font-weight": 600, "font-size": 19 }, node);
  const caption = make("div", { className: "caption" }, make("b", { className: "ink-" + who }, who), make("span"));
  $("#captions").append(caption);
  return { who, n, node, body, legs, eyes, dream, caption, top, cx, cy, up: 0, x: null, goal: null, step: 0, jump: -1e9, state: "asleep", says: "" };
});

function say(who, words) {
  const it = crew[TEAM.indexOf(who)];
  if (it && it.says !== words) it.caption.lastChild.textContent = it.says = words;
}
function homes() { // where they stand: left of the middle asleep, under the star when there is one
  const w = room.wide ? room.w - (room.sheet + 70) * goal.open : room.w, gap = room.wide ? Math.min(158, w / 5) : Math.min(116, w / 3.25);
  return crew.map((it) => w * (room.wide ? crewSpot : 0.5) + (it.n - 1) * gap);
}
const wall = (n) => (room.wide && room.open ? room.w - room.sheet * room.open - 160 - (2 - n) * 118 : Infinity); // the opening page pushes them along
let crewSpot = 0.5;

function drawCrew(t, dt) {
  const spots = homes(), size = room.size;
  let eyesOn = null;
  if (active && active.group) eyesOn = toScreen(active.group.record.x, active.group.record.y);
  for (const it of crew) {
    if (it.x === null) it.x = spots[it.n];
    const awake = it.state !== "asleep";
    it.up += ((awake ? 1 : 0) - it.up) * Math.min(1, dt / (awake ? 170 : 420));
    if (it.pacing) spots[it.n] += Math.sin(t / 900 + it.n * 2.1) * (room.wide ? 30 : 11); // searching: up and down, up and down
    const away = spots[it.n] - it.x, pace = Math.min(Math.abs(away), (awake && it.up > 0.8 ? 0.062 : 0) * dt);
    if (calm) it.x = spots[it.n]; else it.x += awake ? Math.sign(away) * pace : away * Math.min(1, dt / 190); // asleep, they slide along with the snow
    it.x = Math.min(it.x, wall(it.n));
    const walking = pace > 0.1 && awake;
    const busy = it.state === "busy";
    it.step += walking ? dt / 88 : 0;
    const y = ground(it.x), hop = Math.max(0, 1 - Math.abs((t - it.jump - 170) / 170)) * 15;
    const slope = (Math.atan2(ground(it.x + 14) - ground(it.x - 14), 28) * 180) / Math.PI;
    const lift = 6 + it.up * 15, breath = awake ? 0 : Math.sin(t / 900 + it.n * 1.7) * 0.9;
    const sway = walking ? Math.sin(it.step) * 2.6 : busy && !calm ? Math.sin(t / 190 + it.n) * 0.9 : 0;
    it.node.setAttribute("transform", `translate(${it.x.toFixed(1)} ${(y - hop).toFixed(1)}) scale(${size})`);
    it.body.setAttribute("transform", `translate(0 ${(-lift + breath - (walking ? Math.abs(Math.sin(it.step)) * 2 : 0)).toFixed(1)}) rotate(${(slope * 0.5 + sway).toFixed(2)})`);
    it.legs.forEach((leg, i) => {
      const s = i ? 1 : -1, a = walking ? Math.sin(it.step + (i ? Math.PI : 0)) : 0, hip = s * 9, foot = s * (9 + (1 - it.up) * 13) + a * 8, high = walking ? Math.max(0, Math.cos(it.step + (i ? Math.PI : 0))) * 5 : 0;
      for (const part of leg) part.setAttribute("d", `M${hip} ${-lift - 1}L${foot.toFixed(1)} ${(-3 - high).toFixed(1)}h7`);
    });
    // eyes: closed asleep, on the star while thinking, along the lines while reading
    let ex = 0, ey = 0;
    if (awake && eyesOn) { const a = Math.atan2(eyesOn[1] - (y - 70), eyesOn[0] - it.x); ex = Math.cos(a) * 4; ey = Math.sin(a) * 4; }
    if (it.reading) { ex = ((t / 130 + it.n * 3) % 9) - 4.5; ey = 3; }
    const blink = awake && (t + it.n * 1300) % 4100 < 130;
    it.eyes.forEach((eye, i) => {
      const x = it.cx + (i ? 7 : -7) + ex, yy = it.cy + ey;
      eye.setAttribute("d", it.up < 0.5 || blink ? `M${(x - 3.5).toFixed(1)} ${yy.toFixed(1)}q3.500 3 7 0` : `M${x.toFixed(1)} ${(yy - 3).toFixed(1)}v6`);
    });
    const z = ((t / 2600 + it.n * 0.37) % 1 + 1) % 1;
    it.dream.textContent = awake || calm ? "" : "z";
    it.dream.setAttribute("transform", `translate(${22 + z * 13} ${it.top - 24 - z * 26})`);
    it.dream.setAttribute("opacity", (Math.sin(z * Math.PI) * 0.85).toFixed(2));
    it.caption.style.transform = `translate(${it.x.toFixed(1)}px, ${(y + (room.wide ? 11 : 7)).toFixed(1)}px)`;
  }
}

/* ---- things in the air: facts thrown up, claims thrown away ----------------------------------- */
const flying = [];
function throwStar(who, it) {
  const from = crew[TEAM.indexOf(who)];
  from.jump = time.now();
  if (calm) { it.born = time.now(); return; }
  const node = draw("path", { class: "who-" + who, d: star(who, 1.15) }, air);
  flying.push({ node, at: time.now() + 120, wait: 950, x: from.x, y: ground(from.x) + (from.top - 48) * room.size, it });
}
function dropStar(who) {
  const from = crew[TEAM.indexOf(who)];
  if (calm) return;
  const node = draw("path", { d: star(who), fill: "none", stroke: "#fff", "stroke-width": 1.6 }, air);
  flying.push({ node, at: time.now(), wait: 1100, x: from.x, y: ground(from.x) + (from.top - 40) * room.size, away: from.n === 0 ? -1 : 1 });
}
function drawAir(t) {
  for (let i = flying.length - 1; i >= 0; i--) {
    const f = flying[i], p = (t - f.at) / f.wait;
    if (p >= 1) {
      f.node.remove(); flying.splice(i, 1);
      if (f.it) { f.it.born = t; touched.add(f.it.group); }
      continue;
    }
    if (p < 0) { f.node.setAttribute("opacity", 0); continue; }
    let x, y, s = 1, o = 1;
    if (f.it) {
      const [tx, ty] = toScreen(f.it.fact.x, f.it.fact.y), e = swing(p);
      x = f.x + (tx - f.x) * e; y = f.y + (ty - f.y) * (1 - Math.pow(1 - e, 1.7)) - Math.sin(e * Math.PI) * 26; s = 1.25 - 0.25 * e;
    } else {
      x = f.x + f.away * 62 * p; y = f.y - 34 * Math.sin(Math.min(1, p * 1.6) * Math.PI) + 118 * p * p; o = 1 - Math.pow(p, 5); 
    }
    f.node.setAttribute("opacity", o.toFixed(2));
    f.node.setAttribute("transform", `translate(${x.toFixed(1)} ${y.toFixed(1)}) rotate(${(p * 260).toFixed(0)}) scale(${s.toFixed(2)})`);
  }
}

/* ---- the loop ------------------------------------------------------------------------------------ */
const touched = new Set();
let last = 0, lastK = 0;
function frame() {
  const t = time.now(), dt = Math.min(60, Math.max(0, t - last)); last = t;
  for (let i = 0; i < time.jobs.length; i++) if (time.jobs[i].at <= t) time.jobs.splice(i--, 1)[0].job();
  const before = room.open;
  room.open += (goal.open - room.open) * (calm ? 1 : Math.min(1, dt / 190));
  if (Math.abs(goal.open - room.open) < 0.002) room.open = goal.open;
  if (before !== room.open) sheet.style.opacity = room.wide ? Math.max(0, room.open * 4 - 3) : ""; // words only where the page is already white
  if (view.from) {
    const f = view.from, p = calm || !f.wait ? 1 : swing((t - f.at) / f.wait);
    view.x = f.x + (f.to.x - f.x) * p; view.y = f.y + (f.to.y - f.y) * p; view.k = f.k * Math.pow(f.to.k / f.k, p);
    if (p >= 1) view.from = null;
  }
  room.box = { w: room.w - room.sheet * room.open, h: room.target.h, top: room.target.top };
  if (before !== room.open || !$("#hill").hasAttribute("d") || room.redraw) { drawHill(); room.redraw = false; }
  const [ox, oy] = toScreen(0, 0);
  world.setAttribute("transform", `translate(${ox.toFixed(2)} ${oy.toFixed(2)}) scale(${view.k.toFixed(4)})`);
  const zoomed = Math.abs(view.k - lastK) > 0.004; if (zoomed) lastK = view.k;
  let renamed = false;
  for (const group of groups.values()) {
    const young = t - group.born < 1000 || group.facts.some((s) => s.born !== null && t - s.born < 600) || touched.has(group);
    if (zoomed || young) { settle(group); group.facts.forEach(place); renamed = true; }
  }
  if (renamed) nameThem();
  touched.clear();
  drawCrew(t, dt);
  drawAir(t);
}
function run() { frame(); requestAnimationFrame(run); }

/* ---- moving around in the sky ---------------------------------------------------------------------- */
const fingers = new Map();
let moved = 0;
scene.addEventListener("pointerdown", (e) => { fingers.set(e.pointerId, [e.clientX, e.clientY]); moved = 0; });
addEventListener("pointermove", (e) => {
  const was = fingers.get(e.pointerId);
  if (!was) return;
  const dx = e.clientX - was[0], dy = e.clientY - was[1];
  if (fingers.size === 2) {
    const other = [...fingers].find(([id]) => id !== e.pointerId)[1];
    zoom(Math.hypot(e.clientX - other[0], e.clientY - other[1]) / Math.max(1, Math.hypot(was[0] - other[0], was[1] - other[1])), (e.clientX + other[0]) / 2, (e.clientY + other[1]) / 2);
  } else if (e.pointerType === "mouse" || Math.abs(dx) > Math.abs(dy) || !room.wide) {
    view.from = null; view.x -= dx / view.k; view.y -= room.wide || !goal.open ? dy / view.k : 0;
  }
  moved += Math.abs(dx) + Math.abs(dy);
  if (moved > 6) scene.classList.add("held");
  fingers.set(e.pointerId, [e.clientX, e.clientY]);
});
for (const kind of ["pointerup", "pointercancel"]) addEventListener(kind, (e) => { fingers.delete(e.pointerId); scene.classList.remove("held"); });
function zoom(by, x, y) {
  const k = Math.max(0.4, Math.min(2.4, view.k * by)), box = room.box;
  const wx = (x - box.w / 2) / view.k + view.x, wy = (y - box.h / 2 - box.top) / view.k + view.y;
  view.from = null; view.k = k;
  view.x = wx - (x - box.w / 2) / k; view.y = wy - (y - box.h / 2 - box.top) / k;
}
scene.addEventListener("wheel", (e) => { if (room.wide) { e.preventDefault(); zoom(Math.exp(-e.deltaY * 0.0016), e.clientX, e.clientY); } }, { passive: false });

function tip(it) {
  const box = $("#tip");
  if (!it) return void (box.hidden = true);
  box.replaceChildren(it.fact.text, make("small", {}, `${it.fact.site}, brought by ${it.fact.who}`));
  box.hidden = false;
  const [x, y] = toScreen(it.fact.x, it.fact.y);
  box.style.left = Math.max(12, Math.min(room.w - 330, x - 150)) + "px";
  box.style.top = (y > 190 ? y - box.offsetHeight - 16 : y + 18) + "px";
}

/* ---- the white page --------------------------------------------------------------------------------- */
const sheet = $("#sheet");
function open(on) {
  goal.open = on ? 1 : 0;
  document.body.classList.toggle("reading", on);
  measure();
  sheet.hidden = !on;
  if (on) sheet.scrollTop = 0;
  layoutAsk();
}
function layoutAsk() {
  const form = $("#ask");
  if (!room.wide) return void (form.style.cssText = "");
  const w = room.w - room.sheet * goal.open;
  form.style.left = w / 2 - (goal.open ? 10 : 0) + "px";
  form.style.width = Math.min(640, w - 72) + "px";
}
function closing() {
  return make("button", { className: "close", onclick: () => { chosen = null; mark(null); open(false); overview(); history.replaceState(null, "", location.pathname); } }, "Back to the sky");
}
function mark(id) {
  world.classList.toggle("dim", !!id);
  for (const [name, group] of groups) group.node.classList.toggle("on", name === id);
  threads.replaceChildren();
}
const glyph = (who) => { const s = draw("svg", { viewBox: "-10 -10 20 20", "aria-hidden": "true" }); draw("path", { class: "who-" + who, d: star(who, 1.2) }, s); return s; };

const curl = (text) => text.replace(/"/g, (_, at) => (/^$|[\s(\u2014-]/.test(text.charAt(at - 1)) ? "\u201c" : "\u201d"));
const inner = (quote) => curl(quote).replace(/\u201c/g, "\u2018").replace(/\u201d/g, "\u2019"); // speech inside a quote
function factRow(fact, number) {
  const link = make("a", { href: /^https?:/.test(fact.url) ? fact.url : "#", target: "_blank", rel: "noopener noreferrer" }, fact.site);
  const row = make("li", {}, number ? make("span", { className: "n ink-" + fact.who }, String(number)) : glyph(fact.who),
    make("div", {}, fact.text, number ? make("q", {}, inner(fact.quote)) : null, make("div", { className: "from" }, link, `, brought by ${fact.who}`)));
  row.addEventListener("pointerenter", () => light(fact.id, true));
  row.addEventListener("pointerleave", () => light(fact.id, false));
  row.dataset.fact = fact.id;
  return row;
}
function light(id, on) {
  const it = stars.get(id);
  if (it) { it.lit = on; touched.add(it.group); }
}
// "[3]" in the text becomes a small number that leads to its proof; numbers count in reading order
function setAnswer(box, text, order, find) {
  const seen = [], together = (p, sup) => { // a number never begins a line
    const before = p.lastChild, words = before?.nodeType === 3 ? before.data.match(/^([\s\S]*\s)?(\S+)$/) : null;
    if (words) { before.data = words[1] || ""; sup = make("span", { className: "tight" }, words[2], sup); }
    p.append(sup);
  };
  const paragraphs = curl(text.trim()).split(/\n+/).map((line) => {
    const p = make("p");
    line = line.replace(/((?:\s*\[\d+\])+)([.,;:!?]+)/g, "$2$1");
    for (const bit of line.split(/((?:\s*\[\d+\])+)/)) {
      const marks = [...bit.matchAll(/\[(\d+)\]/g)];
      if (!marks.length) { p.append(bit.replace(/\s*\[\d*$/, "")); continue; }
      const sup = make("sup");
      marks.forEach((m, i) => {
        const id = order[m[1] - 1], fact = id && find(id);
        if (!fact) return;
        if (!seen.includes(id)) seen.push(id);
        const n = seen.indexOf(id) + 1;
        const b = make("button", { className: "ink-" + fact.who, type: "button", "aria-label": `Proof ${n}` }, String(n));
        b.onclick = () => { const row = sheet.querySelector(`[data-fact="${id}"]`); if (row) { row.scrollIntoView({ block: "center", behavior: calm ? "auto" : "smooth" }); row.classList.add("lit"); setTimeout(() => row.classList.remove("lit"), 1600); } };
        b.onpointerenter = () => light(id, true); b.onpointerleave = () => light(id, false);
        if (sup.childNodes.length) sup.append("\u2009");
        sup.append(b);
      });
      together(p, sup);
    }
    return p;
  });
  box.replaceChildren(...paragraphs);
  return seen;
}

function show(id, quiet) {
  const group = groups.get(id);
  if (!group || (active && !active.over)) return;
  const r = group.record, mine = new Map([...r.facts, ...(r.borrowed || [])].map((f) => [f.id, f]));
  chosen = id; mark(id);
  const answer = make("div", { className: "answer" });
  const seen = setAnswer(answer, r.answer, r.order, (x) => mine.get(x));
  const used = make("ol", { className: "facts" }, ...seen.map((x, i) => factRow(mine.get(x), i + 1)));
  const rest = [...mine.values()].filter((f) => !seen.includes(f.id));
  sheet.replaceChildren(
    make("div", { className: "top" }, make("span", { className: "cname" }, r.name), closing()),
    make("h2", {}, r.question), ...(r.private ? [secret()] : []), answer,
    make("div", { className: "after" }, make("button", { className: "solid", onclick: () => replay(id) }, "Watch how they got there"), make("span", {}, asked(r))),
    make("h3", {}, "The proof, word for word"), used,
    ...(rest.length ? [make("h3", {}, "Also found on the way"), make("ol", { className: "facts" }, ...rest.map((f) => factRow(f)))] : []),
  );
  open(true);
  lookAtAnswer(r);
  drawThreads(r);
  if (!quiet) history.replaceState(null, "", "#" + id);
  $("#hint").replaceChildren();
}
const asked = (r) => `${r.facts.length ? some(r.facts.length, "fact") : "Answered from the sky"} in ${Math.round(r.ms / 1000)} seconds, ${new Date(r.ts * 1000).toLocaleDateString("en-US", { month: "long", day: "numeric" })}`;
function followed(fact) {
  const from = (fact.built_on || []).map((id) => stars.get(id)).find((s) => s && s.fact.who !== fact.who);
  if (from) thread(from.fact, fact, fact.who);
}
function drawThreads(r) {
  r.facts.forEach(followed);
  for (const f of r.borrowed || []) { const from = stars.get(f.id); if (from) { thread(from.fact, r, f.who); from.group.node.classList.add("on"); } }
}
function lookAtAnswer(r, wait) { // an answer made of old stars is shown together with them
  const old = r.facts.length ? [] : (r.borrowed || []).map((f) => stars.get(f.id)?.fact).filter(Boolean);
  if (!old.length) return lookAt(r.x, r.y + 14, close(), wait);
  const xs = [r, ...old].map((s) => s.x), ys = [r, ...old].map((s) => s.y), box = room.target;
  const [a, b, c, d] = [Math.min(...xs) - 80, Math.max(...xs) + 80, Math.min(...ys) - 45, Math.max(...ys) + 80];
  lookAt((a + b) / 2, (c + d) / 2, Math.max(0.5, Math.min(close(), box.w / (b - a), box.h / (d - c))), wait);
}

const PAGES = {
  how: () => [
    make("div", { className: "top" }, make("span", { className: "cname" }, "How it works"), closing()),
    make("h2", {}, "They sleep until you ask. Then they prove it."),
    make("div", { className: "words" },
      make("p", {}, "Caspar, Melchior and Balthazar are three small computers on Fly Sprites. Right now they are most likely asleep, which costs nothing. Your question wakes them up."),
      make("p", {}, "The question is split in three. Caspar goes for the answer, Melchior for the numbers behind it, Balthazar for the catch. Each one searches the web, reads pages, and copies out the sentence that proves each fact."),
      make("p", {}, "If that sentence is not really on the page, the fact is thrown away. Ordinary code checks that, not the AI. Then the AI looks once more, this time seeing only the sentence and not the page, and cuts the fact down to what it proves."),
      make("p", {}, "They never talk to each other. Whatever one of them proves goes into a shared memory, and the other two read it there. Then each decides whether somebody else’s fact is worth following further. Those are the dashed lines."),
      make("p", {}, "Every star is one proven fact, and stars that mean similar things sit close together. Ask something they already know, and they answer from the sky without going out again."),
      make("p", { className: "small" }, "Questions and answers are public and stay in the sky, unless one is personal: then only you see it, and it is forgotten afterwards. If you tell them something about yourself, they remember it for you alone. ", make("button", { className: "quiet", onclick: forget }, "Forget everything about me"), "."),
      make("p", { className: "small" }, "The memory is a Pinecone index and the thinking is done by an open model on Fireworks. The machines reach both through Fly’s connectors, so none of the three holds a key. ", make("a", { href: "https://github.com/stffinfcti/hackmas-swarm", target: "_blank", rel: "noopener" }, "The code is on GitHub"), "."))],
  all: () => [
    make("div", { className: "top" }, make("span", { className: "cname" }, "All questions"), closing()),
    make("ul", { className: "list" }, ...[...groups.values()].reverse().map(({ record: r }) => make("li", {}, make("button", { onclick: () => show(r.id) }, r.question, make("i", {}, r.name))))),
  ],
};
document.querySelectorAll("[data-open]").forEach((button) => (button.onclick = () => {
  if (active && !active.over) return;
  chosen = null; mark(null); sheet.replaceChildren(...PAGES[button.dataset.open]()); open(true); overview();
  if (!room.wide) sheet.scrollIntoView({ behavior: calm ? "auto" : "smooth" });
}));
async function forget(e) { await fetch("forget", { method: "POST" }); remember([]); if (e.target.isConnected) e.target.replaceWith("Forgotten"); }
function remember(notes) { remembered = notes; suggest(); }

/* ---- a question on its way ---------------------------------------------------------------------------- */
let active = null;

function begin(question, id) {
  const it = (active = { id, question, facts: new Map(), text: "", order: [], thrown: 0, pages: 0, over: false, group: null });
  mark(null);
  it.name = make("span", { className: "cname" }, "\u00a0");
  it.title = make("h2", {}, question);
  it.told = make("p", { className: "told" }, "Thinking about who should look for what.");
  it.answer = make("div", { className: "answer" });
  it.jobs = make("ul", { className: "jobs" });
  it.head = make("h3", { hidden: true }, "What they have proven so far");
  it.list = make("ol", { className: "facts" });
  sheet.replaceChildren(make("div", { className: "top" }, it.name), it.title, it.told, it.answer, it.jobs, it.head, it.list);
  open(true);
  $("#ask button").disabled = true;
  $("#hint").replaceChildren();
  for (const m of crew) if (m.state !== "asleep") say(m.who, "awake"); // what they did for the last question is over
}

const some = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;
function count(it) {
  it.told.textContent = [some(it.pages, "page") + " read", it.group.record.facts.length && some(it.group.record.facts.length, "fact") + " proven", it.thrown && some(it.thrown, "claim") + " thrown away"].filter(Boolean).join(", ") + ".";
}
function borrow(it, fact) { // an old star that helps with this question too
  it.facts.set(fact.id, fact); it.group.record.borrowed.push(fact); it.head.hidden = false; it.list.append(factRow(fact));
  const from = stars.get(fact.id);
  if (from) { thread(from.fact, it.group.record, fact.who); from.group.node.classList.add("on"); }
}
const secret = () => make("p", { className: "told" }, "This one is personal. Only you see it, and it is forgotten afterwards.");
const small = (sentence) => sentence.charAt(0).toLowerCase() + sentence.slice(1);
const brief = (site) => { const parts = site.split("."); while (parts.length > 2 && parts.join(".").length > 19) parts.shift(); return parts.join("."); };
const HAPPENS = {
  star(it, e) {
    const record = { id: it.id, name: e.name, question: e.question, x: e.x, y: e.y, facts: [], borrowed: [] };
    groups.get(it.id)?.node.remove(); groups.delete(it.id);
    it.group = addGroup(record); it.group.born = time.now();
    it.name.textContent = e.name; it.title.textContent = e.question;
    mark(it.id);
    lookAt(e.x, e.y + 14, close(), 1500);
    if (e.private) { record.private = true; it.title.after(secret()); }
  },
  noted(it, e) { remembered = [...new Set([...remembered, ...e.notes])]; it.noted = make("p", { className: "told" }, `Remembered about you: ${e.notes.join(" ")}`); it.told.after(it.noted); },
  remembered(it, e) {
    it.told.textContent = `Already in the sky: ${e.facts.length === 1 ? "one fact" : e.facts.length + " facts"} from earlier questions.`;
    for (const fact of e.facts) borrow(it, fact);
    it.known = e.facts.length;
  },
  enough(it) { it.told.textContent = "They already know this. Nobody has to go out."; for (const m of crew) say(m.who, m.state === "asleep" ? "can sleep on" : "can stay here"); lookAtAnswer(it.group.record); },
  sent(it, e) {
    if (!it.known) it.told.textContent = "Three machines are on their way.";
    crewSpot = crewSpot > 0.5 ? 0.42 : 0.58;
    for (const part of e.parts) {
      say(part.who, "waking up");
      it.jobs.append(make("li", {}, make("b", { className: "ink-" + part.who }, part.who), " goes to " + small(part.look_for)));
    }
  },
  awake(it, e) { const m = crew[TEAM.indexOf(e.who)]; if (m.state === "asleep") m.jump = time.now(); m.state = "busy"; say(e.who, "awake"); },
  search(it, e) {
    const m = crew[TEAM.indexOf(e.who)]; m.reading = false; m.pacing = true;
    say(e.who, e.because.length ? "following up" : "searching");
    if (e.because.length) {
      const by = [...new Set(e.because.map((x) => it.facts.get(x)?.who).filter((w) => w && w !== e.who))];
      it.jobs.children[TEAM.indexOf(e.who)].replaceChildren(make("b", { className: "ink-" + e.who }, e.who), by.length ? ` read what ${by.join(" and ")} found, and goes on to ` : " goes on to ", small(e.look_for));
    }
  },
  read(it, e) { const m = crew[TEAM.indexOf(e.who)]; m.reading = true; m.pacing = false; say(e.who, "reading " + brief(e.site)); it.pages++; count(it); },
  found(it, e) {
    const fact = { ...e }; it.facts.set(e.id, fact); it.group.record.facts.push(fact);
    const s = addStar(it.group, fact, false);
    throwStar(e.who, s); say(e.who, "found something"); count(it);
    it.head.hidden = false; it.list.prepend(factRow(fact));
    later(1400, () => active === it && followed(fact));
  },
  dropped(it, e) { it.thrown++; count(it); dropStar(e.who); say(e.who, "no proof, thrown away"); },
  known(it, e) {
    say(e.who, e.by === e.who ? "had that already" : `${e.by} had that already`);
    if (e.fact) borrow(it, e.fact);
  },
  back(it, e) { const m = crew[TEAM.indexOf(e.who)]; m.state = "awake"; m.reading = m.pacing = false; say(e.who, `brought ${e.kept}`); },
  lost(it, e) { const m = crew[TEAM.indexOf(e.who)]; m.state = "asleep"; m.reading = m.pacing = false; say(e.who, "did not wake up"); },
  writing(it, e) { it.order = e.facts; it.told.textContent = ""; it.told.hidden = true; it.jobs.hidden = true; },
  text(it, e) { it.text += e.piece; setAnswer(it.answer, it.text, it.order, (id) => it.facts.get(id)); },
  no(it, e) {
    it.told.hidden = true; it.jobs.hidden = true; it.head.hidden = true; it.list.replaceChildren();
    it.answer.replaceChildren(make("p", {}, e.why));
    if (it.group) { it.group.node.remove(); groups.delete(it.id); it.group = null; }
    mark(null); sheet.querySelector(".top").append(closing()); it.failed = true;
  },
  done(it, e) {
    const r = it.group.record;
    Object.assign(r, { answer: it.text, order: it.order, ms: e.ms, ts: r.ts || Date.now() / 1000 });
  },
};
function happen(event) {
  const it = active;
  if (it && HAPPENS[event.kind]) HAPPENS[event.kind](it, event);
}
function finish() {
  const it = active;
  if (!it || it.over) return;
  it.over = true;
  $("#ask button").disabled = false;
  for (const m of crew) { m.reading = m.pacing = false; if (m.state === "busy") m.state = "awake"; }
  if (!it.failed && it.group?.record.answer) { const top = sheet.scrollTop; show(it.id, it.replay); sheet.scrollTop = top; }
  suggest(it.failed ? null : "after");
  drawLinks();
  rest();
}

/* ---- talking to the server ------------------------------------------------------------------------------ */
async function ask(question) {
  const after = chosen || (active && active.over && !active.failed ? active.id : "");
  const hint = $("#hint");
  hint.classList.remove("no");
  $("#ask button").disabled = true;
  hint.textContent = "Knocking.";
  try {
    const reply = await fetch("ask", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ question, after }) });
    const said = await reply.json();
    if (!said.id) throw new Error(said.no);
    $("#question").value = "";
    if (said.again) return await again(said.id);
    begin(question, said.id);
    await listen(said.id);
  } catch (trouble) {
    hint.classList.add("no");
    hint.textContent = trouble instanceof TypeError || !trouble.message ? "The door did not open. Try again in a moment." : trouble.message;
  }
  $("#ask button").disabled = false;
}
async function again(id) { // somebody asked exactly this today
  if (!groups.has(id)) addGroup((await (await fetch("sky")).json()).find((record) => record.id === id));
  show(id); drawLinks();
  $("#ask button").disabled = false;
  $("#hint").textContent = "That was asked today. This is what they found.";
}
async function listen(id, tries = 0) {
  let count = 0, done = false; // events already played are skipped when the line breaks and we call back
  const skip = active.heard || 0;
  try {
    const reply = await fetch("runs/" + id), reader = reply.body.getReader(), words = new TextDecoder();
    let rest = "";
    for (;;) {
      const { value, done: end } = await reader.read();
      if (end) break;
      rest += words.decode(value, { stream: true });
      const lines = rest.split("\n"); rest = lines.pop();
      for (const line of lines) if (line.trim()) { if (++count > skip) { active.heard = count; const e = JSON.parse(line); happen(e); if (e.kind === "done" || e.kind === "no") done = true; } }
    }
  } catch (trouble) { if (tries > 5) throw trouble; }
  if (!done && tries < 6) { await new Promise((go) => setTimeout(go, 800)); return listen(id, tries + 1); }
  finish();
}
async function replay(id, speed = 1) {
  const group = groups.get(id), reply = await fetch("runs/" + id), text = await reply.text();
  const events = text.trim().split("\n").map((line) => JSON.parse(line)), ts = group.record.ts;
  for (const s of group.facts) stars.delete(s.fact.id);
  group.node.remove(); groups.delete(id);
  begin(group.record.question, id); active.replay = true;
  play(events, speed, () => { if (active.group) active.group.record.ts = ts; });
}
function play(events, speed = 1, atEnd) {
  const mine = active;
  for (const e of events) later(e.t / speed, () => active === mine && happen(e));
  later(events[events.length - 1].t / speed + 50, () => { if (active === mine) { atEnd && atEnd(); finish(); } });
}

// they wake up when somebody starts typing, not when the question arrives
let knocked = -1e9;
async function knock() {
  if (time.now() - knocked < 28000 || (active && !active.over)) return;
  knocked = time.now();
  try {
    const took = await (await fetch("wake", { method: "POST" })).json();
    for (const m of crew) if (took[m.who] != null && m.state === "asleep") { m.state = "awake"; m.jump = time.now(); say(m.who, `awake in ${(took[m.who] / 1000).toFixed(1)} s`); }
    rest();
  } catch { /* the question itself will wake them */ }
}
let bedtime = 0;
function rest() { // a sprite goes back to sleep half a minute after the last request
  const mine = ++bedtime;
  later(30000, () => { if (mine === bedtime && !(active && !active.over)) for (const m of crew) { m.state = "asleep"; say(m.who, "asleep"); } });
}

/* ---- the door ---------------------------------------------------------------------------------------------- */
const IDEAS = ["Can fish see the stars?", "What did people use before toilet paper?", "Is it colder at the South Pole or the North Pole?", "How much does a cloud weigh?", "Why do cats sit on keyboards?", "Who decides how long a second is?", "Can a penguin get a sunburn?", "How far away is the horizon?"];
let remembered = []; // what this visitor has told them
function suggest(when) {
  const hint = $("#hint");
  hint.classList.remove("no");
  if (remembered.length) return void hint.replaceChildren(`They remember about you: ${remembered.join(" ")} `, make("button", { type: "button", onclick: forget }, "Forget it"));
  const pick = [...IDEAS].filter((q) => ![...groups.values()].some((g) => g.record.question === q)).sort(() => Math.random() - 0.5).slice(0, room.wide && !goal.open ? 2 : 1);
  hint.replaceChildren(when === "after" ? "Ask further, or try " : "Try ", ...pick.flatMap((q, i) => [i ? " or " : "", make("button", { type: "button", onclick: () => { $("#question").value = q; $("#question").focus(); } }, q.slice(0, -1))]), "?");
}
$("#question").addEventListener("input", knock);
$("#ask").addEventListener("submit", (e) => { e.preventDefault(); const q = $("#question").value.trim(); if (q.length > 2 && !(active && !active.over)) ask(q); });
addEventListener("resize", () => { measure(); layoutAsk(); room.redraw = true; for (const it of crew) it.x = homes()[it.n]; });
addEventListener("keydown", (e) => { if (e.key === "Escape" && goal.open && !(active && !active.over)) sheet.querySelector(".close")?.click(); });

async function start() {
  measure(); drawGrid(); layoutAsk(); last = time.now();
  for (const m of crew) say(m.who, "asleep");
  let records = [];
  try { records = await (await fetch("sky")).json(); } catch { $("#hint").textContent = "The sky did not load. Try again in a moment."; }
  for (const record of records) addGroup(record);
  for (const g of groups.values()) g.born = -1e9;
  room.box = room.target; overview(0);
  drawLinks(); suggest();
  document.fonts.load("italic 500 16px Alegreya").then(() => { for (const g of groups.values()) g.wide = 0; lastK = 0; }); // measured again once the letters are here
  if (!location.search.includes("film")) fetch("me").then((reply) => reply.json()).then((notes) => notes.length && remember(notes)).catch(() => {});
  const wanted = location.hash.slice(1);
  if (groups.has(wanted)) show(wanted);
}
window.wise = { time, frame, begin, play, happen, finish, show, overview, groups, stars, crew, view, room, goal, open, lookAt, suggest, addGroup, drawLinks, knock, say, remember };
start().then(() => { if (!location.search.includes("film")) run(); });
