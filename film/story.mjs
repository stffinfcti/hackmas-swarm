// What the film tells, and when, in seconds. The runs are three real questions, kept as they came.
import fs from "fs";
const read = (name) => JSON.parse(fs.readFileSync(new URL(`runs/${name}.json`, import.meta.url), "utf8"));

export const scenes = { first: read("first"), personal: read("personal"), known: read("known") };
export const sky = read("sky").filter((q) => !Object.values(scenes).some((run) => run.id === q.id)); // the others are up there from the start
export const end = ["sprite-alpha-caqib.sprites.app", "Three Fly Sprites, one Pinecone memory. Ask them something."];

export function tell(film) { // runs inside the page, see scene.mjs
  const { say, type, press, wake, send, moment, scroll, knows, back, sleep } = film, { first, personal, known } = film.scenes;
  const writes = (e) => e.kind === "text";
  say(-1, 3.2, "Three small computers on Fly Sprites,\nasleep until you ask.");

  // a question, from the first letter to the proof
  let s = type(3.4, first.question);
  wake(3.65, first);
  say(3.45, s + 0.35, "They wake up while you type.");
  s = press(s + 0.3);
  let done = send(s, first);
  const further = moment(first, s, (e) => e.kind === "search" && e.because.length);
  // every line stays long enough for somebody who sees this for the first time
  const a = s + 2.7, b = Math.max((further || 0) - 0.1, a + 2.5), c = Math.max(moment(first, s, writes), b + 2.7);
  say(s + 0.5, a, "One question, three jobs.");
  say(a + 0.15, b, "Every star is a fact\nwith the sentence that proves it.");
  say(b + 0.15, c, "They never talk. They read\neach other’s facts in Pinecone.");
  say(c + 0.15, done + 3.4, "Every claim in the answer\nleads to its proof.");
  scroll(done + 1.2, done + 2.8, 330);

  // one that depends on who is asking
  knows(done + 3.3, personal.knows);
  say(done + 3.7, done + 6.6, "It remembers what you tell it.");
  s = press(type(done + 4.2, personal.question, 0.042) + 0.25);
  done = send(s, personal);
  const answer = moment(personal, s, writes);
  say(s + 0.7, answer - 0.05, "Only you see this one.");
  say(answer + 0.1, done + 2.6, "And the answer fits you.");

  // one they have been asked before
  knows(done + 2.8, []);
  s = press(type(done + 2.9, known.question, 0.042) + 0.25);
  done = send(s, known);
  say(s + 0.5, done + 1.9, "Learned once, known for good.\nNobody has to go out.");

  s = done + 2.1;
  back(s);
  sleep(s + 2);
  say(s + 1.9, s + 7, "Asleep again.\nThat costs nothing.");
  film.ending = s + 2.8;
  film.length = s + 6.8;
}
