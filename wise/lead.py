"""The machine with the public page. Takes a question, sends the three out, writes the answer.

    question -> what do we know already? -> split in three -> machines work -> answer from facts

Everything that happens is an event on a list. The page shows the list as it grows, and the
finished list is kept on disk, so any question can be watched again exactly as it went.
"""
import argparse
import concurrent.futures
import datetime
import gzip
import hashlib
import http.cookies
import http.server
import json
import pathlib
import re
import threading
import time
import traceback
import urllib.parse
import urllib.request
import uuid

from . import HOME, SETTINGS, memory, mind, sky, worker

LONGEST = 300  # characters in a question
AT_ONCE, IN_LINE = 2, 6  # questions being worked on, and waiting behind them
PER_DAY, PER_VISITOR = SETTINGS.get("per_day", 80), SETTINGS.get("per_visitor", 12)
PATIENCE = 40  # seconds the lead waits for the machines
RELATED = 0.33  # closer in meaning than this, and an old fact is worth a look
LIKE = 0.62  # closer than this, and two machines may have brought back the same fact at the same moment

PLAN = """You lead three small research computers. Somebody asks something; you decide how to split the work.

Caspar goes for the answer itself. Melchior goes for the numbers, dates and background that make it exact. Balthazar goes for the catch: what people get wrong about it, or what would make the obvious answer false.

Give back JSON:
- "fit": "yes" for an ordinary question or request for information. "private" when strangers should not read this question and its answer: it contains a full name with a problem, a phone number or address, or a health matter of the asker or somebody they know. "no" when a decent public library would not help with it (harming somebody, sexual content, hate) or when there is nothing to find out in it.
- "why_not": when fit is "no", one friendly, dry sentence to the asker. Else "".
- "question": the question written out so that it makes sense without anything said before. Keep the asker's words where you can.
- "name": what an old star atlas would call the constellation of this question. Two or three words, starting with "The", dry and a little funny, about the subject: "The Lesser Goldfish", "The Cold Telephone", "The Reluctant Turkey". Never the name of a person.
- "about_asker": lasting facts the asker states about themselves in this question, each a full short sentence ("Lives in Oslo.", "Has a small balcony."). Usually empty. Nothing that is listed under "About the asker" already. Never guess, and never note health, religion, politics or anything sad.
- "useful": the numbers of the facts already in memory that help with this question. Often empty.
- "enough": true only when those facts answer the whole question by themselves and cannot have changed since. Then nobody is sent out.
- "parts": exactly three, in the order Caspar, Melchior, Balthazar. "look_for" is one plain sentence saying what that computer should find out, starting with a verb. "search" is what it types into a web search first: specific, 4 to 10 words, no quotation marks. The three must not overlap: if two of them could bring back the same fact, change one. Do not look for what is already known. When something about the asker matters (where they live, what they have), use it.
- "depends": would the best answer be a different one for somebody who lives elsewhere, owns something else, cannot eat everything or is of another age, and does the question not say which it is? true for "When does the sun set today?" and "Which pet should I get?", false for "Why is the sky blue?" and "When does the sun set in Oslo?"."""
PLAN_SHAPE = {
    "type": "object",
    "properties": {
        "fit": {"type": "string", "enum": ["yes", "private", "no"]},
        "why_not": {"type": "string"},
        "question": {"type": "string"},
        "name": {"type": "string"},
        "about_asker": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
        "useful": {"type": "array", "items": {"type": "integer"}},
        "enough": {"type": "boolean"},
        "parts": {"type": "array", "minItems": 3, "maxItems": 3, "items": {
            "type": "object",
            "properties": {"look_for": {"type": "string"}, "search": {"type": "string"}},
            "required": ["look_for", "search"],
        }},
        "depends": {"type": "boolean"},
    },
    "required": ["fit", "why_not", "question", "name", "about_asker", "useful", "enough", "parts", "depends"],
}

ANSWER = """You write the answer to somebody's question. You may use only the numbered facts you are given; each was found on a real page and checked.

- The first sentence answers the question straight, in plain words.
- 45 to 95 words in all. Choose: take the facts that answer it best and leave the others out. Say each thing once.
- Everyday words, short sentences, a dry calm voice. No headings, no lists, no bold, and full stops instead of dashes.
- After every claim put the number of its fact in square brackets, like [3]. One number per bracket. A sentence without a fact behind it has no place here.
- When facts disagree, say so in a few words and say how far apart they are ("accounts differ: 20 or 40 miles"). When something the asker needs is missing, say in one short sentence what could not be found. Do not fill holes from your own knowledge.
- If one of the facts is surprising and belongs to the question, keep it for last. Never end on a summary.
- Speak to the asker as "you". If you know something about them that matters here, use it naturally, once.
- Do not mention facts, sources, machines or searching."""


# ---- one question ----------------------------------------------------------------------------

class Run:
    def __init__(self, question, visitor, after=None, private=False):
        self.id = uuid.uuid4().hex[:10]
        self.asked, self.visitor, self.after = question, visitor, after
        self.began, self.events, self.news = time.monotonic(), [], threading.Condition()
        self.finished = False
        self.private = private  # only this visitor may see it, and nothing of it is kept
        self.record = {"id": self.id, "ts": round(time.time(), 1), "question": question}
        self.stars, self.lines, self.facts = [], [], []
        self.old = []  # facts from earlier questions that help with this one
        self.placing, self.space = threading.Lock(), None
        self.tokens, self.no_search = 0, False

    def tell(self, kind, **about):
        with self.news:
            self.events.append({"t": round((time.monotonic() - self.began) * 1000), "kind": kind, **about})
            self.news.notify_all()

    def finish(self):
        with self.news:
            self.finished = True
            self.news.notify_all()

    # -- the work --

    def go(self):
        today = datetime.datetime.now().strftime("%A, %B %-d, %Y")
        you = f"you-{self.visitor}"
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            old = pool.submit(memory.recall_if_awake, memory.WORLD, self.asked, 12, patience=2.5)
            notes = pool.submit(memory.recall_if_awake, you, self.asked, 8, patience=2.5)
            where = pool.submit(memory.meaning, [self.asked], "query")
            old, notes, meaning = [f for f in old.result() if f["near"] >= RELATED], notes.result(), where.result()[0]
        before = ""
        if self.after:
            before = f"Just before this they asked: {self.after['question']}\nand were told: {self.after.get('answer', '')}\n\n"
        # What is public is planned and answered without knowing the asker, so nothing about them can
        # slip into it. Only when the answer depends on who asks, their drawer is opened, and from
        # then on the question is theirs alone.
        plan = self.plan(old, notes if self.private else [], before, today)
        if notes and plan["depends"] and not self.private:
            self.private = True
            plan = self.plan(old, notes, before, today)
        if plan["fit"] == "no":
            self.record["refused"] = True
            return self.tell("no", why=plan["why_not"])
        self.private = self.private or plan["fit"] == "private"
        self.space = f"private-{self.id}" if self.private else memory.WORLD
        x, y = SKY.place(meaning)
        self.stars.append((x, y, meaning))
        self.record.update(question=plan["question"] or self.asked, name=plan["name"], x=x, y=y, parts=plan["parts"])
        self.tell("star", id=self.id, x=x, y=y, name=plan["name"], question=self.record["question"], private=self.private)
        told = {note["text"].lower() for note in notes}
        fresh = [note for note in plan["about_asker"] if note.strip() and note.lower() not in told]
        if fresh:
            memory.later(memory.save, you, [
                {"_id": hashlib.sha1(note.lower().encode()).hexdigest()[:12], "text": note, "ts": round(time.time(), 1)} for note in fresh])
            self.tell("noted", notes=fresh)
        self.old = [old[n - 1] for n in dict.fromkeys(plan["useful"]) if 0 < n <= len(old)]
        if self.old:
            self.tell("remembered", facts=[self.short(fact) for fact in self.old])
        if not (plan["enough"] and self.old):
            self.send_out(plan["parts"], today)
        else:
            self.tell("enough")
        self.write(self.old + self.facts, notes, fresh, today)

    def plan(self, old, notes, before, today):
        plan = mind.think(
            PLAN,
            f"Today is {today}.\n\nAbout the asker: {' '.join(note['text'] for note in notes) or 'nothing known'}\n\n"
            f"Facts already in memory:\n{self.listed(old) or 'none'}\n\n{before}The question: {self.asked}",
            PLAN_SHAPE, 800, 0.4,
        )
        self.tokens += mind.spent()
        return plan

    def send_out(self, parts, today):
        team = list(SETTINGS["team"].items())
        self.tell("sent", parts=[{"who": who, "look_for": part["look_for"]} for (who, _), part in zip(team, parts)])
        order = {"run": self.id, "question": self.record["question"], "today": today, "space": self.space}
        crew = [
            threading.Thread(target=self.follow, args=(who, door, {**order, **part}), daemon=True)
            for (who, door), part in zip(team, parts)
        ]
        until = time.monotonic() + PATIENCE
        for machine in crew:
            machine.start()
        for machine in crew:
            machine.join(max(0, until - time.monotonic()))

    def follow(self, who, door, order):
        """Hand a machine its job and pass on everything it says. Calling it is what wakes it up."""
        began, back = time.monotonic(), False
        try:
            request = urllib.request.Request(door + "/work", data=json.dumps(order).encode(), headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=PATIENCE) as reply:
                for line in reply:
                    said = json.loads(line)
                    kind = said.pop("kind")
                    if self.finished:
                        return
                    if kind == "found":
                        self.take(who, said)
                        continue
                    if kind == "known":
                        self.met(who, said["fact"])
                        continue
                    if kind == "awake":
                        said["ms"] = round((time.monotonic() - began) * 1000)
                    if kind == "trouble" and "nobody could search" in said["what"]:
                        self.no_search = True
                    if kind == "back":
                        back = True
                        self.tokens += said["tokens"]
                    self.tell(kind, who=who, **said)
            trouble = "went quiet"
        except (OSError, ValueError) as error:
            trouble = str(error)[:200]
        if not back and not self.finished:
            self.tell("lost", who=who, why=trouble)

    def met(self, who, fact):
        """A machine came across something that is already in the memory. If an earlier question
        brought it there, it belongs to this answer too."""
        with self.placing:
            ours = fact["run"] == self.id or fact["id"] in {old["id"] for old in self.old}
            if not ours:
                self.old.append(fact)
        self.tell("known", who=who, by=fact["who"], text=fact["text"], id=fact["id"], fact=None if ours else self.short(fact))

    def take(self, who, fact):
        meaning = memory.meaning([fact["text"]])[0]
        with self.placing:
            near = [mine for mine, (_, _, other) in zip(self.facts, self.stars[1:]) if sky.likeness(meaning, other) >= LIKE]
            same = worker.twin(fact["text"], near[-6:])
            self.tokens += mind.spent()
            if same:
                memory.later(memory.forget, self.space, [fact["id"]])
                return self.tell("known", who=who, by=same["who"], text=same["text"], id=same["id"], fact=None)
            x, y, join = sky.place_fact(meaning, self.stars, self.lines)
            self.stars.append((x, y, meaning))
            self.lines.append((join, len(self.stars) - 1))
            fact.update(who=who, x=x, y=y, join=join)
            self.facts.append(fact)
            self.tell("found", **fact)

    def write(self, facts, notes, fresh, today):
        if not facts:
            self.record["refused"] = True
            return self.tell("no", why=(
                "The open search they use is out of breath. It is free, and it comes back within the hour." if self.no_search
                else "They looked, and came back with empty hands. Try asking it another way."))
        self.tell("writing", facts=[fact["id"] for fact in facts])
        about = " ".join([n["text"] for n in notes if self.private] + fresh)
        text = ""
        for piece in mind.speak(
            ANSWER,
            f"Today is {today}.\nAbout the asker: {about or 'nothing known'}\n\nFacts:\n{self.listed(facts)}\n\nThe question: {self.record['question']}",
        ):
            text += piece
            self.tell("text", piece=piece)
        used = [facts[int(n) - 1] for n in dict.fromkeys(re.findall(r"\[(\d+)\]", text)) if 0 < int(n) <= len(facts)]
        mine = {fact["id"] for fact in self.facts}
        self.record.update(
            answer=text.strip(), order=[fact["id"] for fact in facts], cites=[fact["id"] for fact in used],
            facts=self.facts, borrowed=[self.short(fact) for fact in facts if fact["id"] not in mine],
            ms=round((time.monotonic() - self.began) * 1000), tokens=self.tokens,
        )
        self.tell("done", ms=self.record["ms"], cites=self.record["cites"])

    @staticmethod
    def listed(facts):
        def when(fact):
            return datetime.date.fromtimestamp(fact["ts"]).strftime("%b %-d, %Y") if fact.get("ts") else "today"

        return "\n".join(f"[{n}] {fact['text']} ({fact['site']}, read {when(fact)})" for n, fact in enumerate(facts, 1))

    @staticmethod
    def short(fact):
        return {key: fact.get(key) for key in ("id", "text", "quote", "url", "site", "title", "who", "ts", "run")}


# ---- everything asked so far -------------------------------------------------------------------

class Sky:
    """Finished questions, kept as one small file each."""

    def __init__(self, folder):
        self.folder, self.lock, self.runs, self.places = folder, threading.Lock(), {}, []
        folder.mkdir(parents=True, exist_ok=True)
        for file in sorted(folder.glob("*.json")):
            kept = json.loads(file.read_text())
            self.runs[kept["record"]["id"]] = kept
        self.runs = dict(sorted(self.runs.items(), key=lambda item: item[1]["record"]["ts"]))
        self.places = [(k["record"]["x"], k["record"]["y"], k["meaning"]) for k in self.runs.values()]

    def asked_today(self, question):
        """The same question again, on the same day? Then the answer is already up there. This compares
        with the written-out question: "And in summer?" means something else every time."""
        same, since = re.findall(r"\w+", question.lower()), time.time() - 86400
        with self.lock:
            for kept in self.runs.values():
                if kept["record"]["ts"] > since and same == re.findall(r"\w+", kept["record"]["question"].lower()):
                    return kept["record"]["id"]

    def place(self, meaning):
        with self.lock:
            x, y = sky.place_question(meaning, self.places)
            self.places.append((x, y, meaning))
            return x, y

    def keep(self, run):
        if run.record.get("refused") or "answer" not in run.record or run.private:
            with self.lock:  # its place in the sky is free again
                if run.stars:
                    self.places = [place for place in self.places if place[2] is not run.stars[0][2]]
            return
        events = [event for event in run.events if event["kind"] != "noted"]  # what you told them about yourself is not for others
        kept = {"record": run.record, "events": events, "meaning": [round(v, 5) for v in run.stars[0][2]]}
        with self.lock:
            self.runs[run.id] = kept
            (self.folder / f"{run.id}.json").write_text(json.dumps(kept))

    def everything(self):
        with self.lock:
            return [kept["record"] for kept in self.runs.values()]


# ---- the door ------------------------------------------------------------------------------------

class Desk:
    """Who may ask, and how much. Also the line in front of the door."""

    def __init__(self):
        self.lock, self.live, self.day, self.count, self.visitors = threading.Lock(), {}, None, 0, {}
        self.seats, self.waiting, self.knocked = threading.Semaphore(AT_ONCE), 0, -1e9

    def ask(self, question, visitor, address, after=None, private=False):
        with self.lock:
            today = datetime.date.today()
            if today != self.day:
                self.day, self.count, self.visitors = today, 0, {}
            if self.count >= PER_DAY:
                return None, "They have walked enough for today. Everything they found is still up there: pick a star."
            if max(self.visitors.get(visitor, 0), self.visitors.get(address, 0)) >= PER_VISITOR:
                return None, "That was your last one for today. The sky stays open."
            if self.waiting >= IN_LINE:
                return None, "There is a line at the door. Try again in a minute."
            self.count += 1
            for who in {visitor, address}:
                self.visitors[who] = self.visitors.get(who, 0) + 1
            run = Run(question, visitor, after, private)
            self.live[run.id] = run
            self.waiting += 1
        threading.Thread(target=self.work, args=(run,), daemon=True).start()
        return run, None

    def wake(self):
        """Somebody is typing. Knock on all three doors, so nobody has to wait for sleepers later.
        Returns how long each one took to answer, in milliseconds."""
        with self.lock:
            if time.monotonic() - self.knocked < 25:
                return {}
            self.knocked = time.monotonic()
        memory.later(memory.warm_up)

        def knock(door):
            began = time.monotonic()
            try:
                with urllib.request.urlopen(door + "/", timeout=8):
                    return round((time.monotonic() - began) * 1000)
            except OSError:
                return None

        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            return dict(zip(SETTINGS["team"], pool.map(knock, SETTINGS["team"].values())))

    def work(self, run):
        with self.seats:
            with self.lock:
                self.waiting -= 1
            try:
                run.go()
            except Exception:  # whatever it was, the visitor must not sit in front of a page that never ends
                traceback.print_exc()
                run.record["refused"] = True
                run.tell("no", why="Something between the machines broke. It is not you. Try once more.")
            SKY.keep(run)
            run.finish()
            if run.private and run.space:
                try:
                    memory.forget(run.space)
                except memory.MemoryTrouble:
                    traceback.print_exc()
        time.sleep(600)  # long enough for a phone that lost its connection to come back
        with self.lock:
            self.live.pop(run.id, None)


KINDS = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".woff2": "font/woff2", ".svg": "image/svg+xml", ".png": "image/png", ".json": "application/json", ".mp4": "video/mp4"}


class Door(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_):
        pass

    def visitor(self):
        """A random name in a cookie. It opens this visitor's own drawer in the memory and nothing else."""
        cookie = http.cookies.SimpleCookie(self.headers.get("Cookie", "")).get("wise")
        if cookie and re.fullmatch(r"[0-9a-f]{32}", cookie.value):
            return cookie.value, None
        name = uuid.uuid4().hex
        return name, f"wise={name}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax; Secure"

    def reply(self, body, kind="application/json", code=200, cookie=None, keep="no-store"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        if len(data) > 1000 and "gzip" in self.headers.get("Accept-Encoding", "") and kind.split("/")[0] in ("text", "application", "image/svg+xml"):
            data = gzip.compress(data, 6)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", keep)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'self'")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        path = urllib.parse.urlsplit(self.path).path
        if path == "/sky":
            memory.later(memory.warm_up)
            return self.reply(SKY.everything())
        if path.startswith("/runs/"):
            return self.stream(path[6:])
        if path == "/me":
            name, cookie = self.visitor()
            notes = [] if cookie else memory.recall(f"you-{name}", "about me", 20)
            return self.reply([note["text"] for note in notes])
        file = (HOME / "page" / (path.lstrip("/") or "index.html")).resolve()
        if (HOME / "page") not in file.parents or not file.is_file():
            return self.reply({"no": "Nothing here."}, code=404)
        body = file.read_bytes()
        if file.name == "index.html":  # links in a preview must be whole
            here = re.sub(r"[^\w.:-]", "", self.headers.get("Host", ""))
            body = body.replace(b"HERE", f"https://{here}".encode())
        self.reply(body, KINDS.get(file.suffix, "application/octet-stream"),
                   keep="public, max-age=31536000, immutable" if file.suffix == ".woff2" else "no-cache")

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(size) if 0 < size <= 4000 else b"{}"
        name, cookie = self.visitor()
        if self.path == "/forget":
            memory.forget(f"you-{name}")
            return self.reply({"ok": True})
        if self.path == "/wake":
            return self.reply(DESK.wake())
        if self.path != "/ask":
            return self.reply({"no": "Nothing here."}, code=404)
        try:
            said = json.loads(body)
            question, after = " ".join(str(said["question"]).split()), str(said.get("after") or "")
        except (ValueError, KeyError, TypeError):
            return self.reply({"no": "That did not arrive in one piece."}, code=400)
        if not 3 <= len(question) <= LONGEST:
            return self.reply({"no": f"Between 3 and {LONGEST} characters, please."}, code=400)
        again = SKY.asked_today(question)
        if again:
            return self.reply({"id": again, "again": True}, cookie=cookie)
        live = DESK.live.get(after)
        mine = live if live and live.visitor == name else None
        earlier = mine.record if mine else (SKY.runs.get(after) or {}).get("record")
        address = self.headers.get("Fly-Client-IP") or self.client_address[0]
        run, why_not = DESK.ask(question, name, address, earlier, bool(mine and mine.private))  # personal stays personal
        self.reply({"id": run.id} if run else {"no": why_not}, code=200 if run else 429, cookie=cookie)

    def stream(self, name):
        """All events of a question so far, then every new one as it happens."""
        run = DESK.live.get(name)
        if run is None:
            kept = SKY.runs.get(name)
            if not kept:
                return self.reply({"no": "Nobody asked that."}, code=404)
            return self.reply("\n".join(json.dumps(event) for event in kept["events"]).encode(), "application/x-ndjson")
        mine = run.visitor == self.visitor()[0]
        if run.private and not mine:
            return self.reply({"no": "Nobody asked that."}, code=404)
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        sent = 0
        while True:
            with run.news:
                run.news.wait_for(lambda: len(run.events) > sent or run.finished, timeout=10)
                fresh, over = run.events[sent:], run.finished
            sent += len(fresh)
            try:
                self.wfile.write(b"".join(json.dumps(event).encode() + b"\n" for event in fresh if mine or event["kind"] != "noted") or b"\n")
                self.wfile.flush()
            except OSError:
                return
            if over and sent == len(run.events):
                return


SKY = DESK = None


def main():
    global SKY, DESK
    options = argparse.ArgumentParser()
    options.add_argument("--port", type=int, default=8080)
    options.add_argument("--keep", default=str(HOME.parent / "wise-sky"), help="folder for finished questions")
    options = options.parse_args()
    SKY, DESK = Sky(pathlib.Path(options.keep)), Desk()
    http.server.ThreadingHTTPServer(("0.0.0.0", options.port), Door).serve_forever()


if __name__ == "__main__":
    main()
