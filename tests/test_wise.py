"""Runs without the internet, without a key and without a sprite: python3 -m unittest tests.test_wise

The model, the memory and the web are replaced by small stand-ins, so what is tested is
the part that must never be left to a model: proof, privacy, limits and the order of things.
"""
import json
import os
import pathlib
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

os.environ.setdefault("WISE_SETTINGS", str(pathlib.Path(__file__).with_name("settings.json")))
from wise import SETTINGS, lead, memory, mind, sky, web, worker  # noqa: E402


class FakeMemory:
    """Drawers in a dict. Two texts are alike when they share words."""

    def __init__(self):
        self.drawers = {}

    @staticmethod
    def _like(one, other):
        a, b = set(web._words(one)), set(web._words(other))
        return len(a & b) / max(1, len(a | b))

    def save(self, space, things):
        for thing in things:
            self.drawers.setdefault(space, {})[thing["_id"]] = dict(thing)

    def recall(self, space, about, limit=8, where=None, patience=12.0):
        rows = []
        for name, thing in self.drawers.get(space, {}).items():
            if where and not all(self._fits(thing, rule) for rule in where.get("$and", [where])):
                continue
            rows.append({**{k: v for k, v in thing.items() if k != "_id"}, "id": name, "near": self._like(about, thing["text"])})
        return sorted(rows, key=lambda row: -row["near"])[:limit]

    @staticmethod
    def _fits(thing, rule):
        (field, test), = rule.items()
        return thing.get(field) == test["$eq"] if "$eq" in test else thing.get(field) != test["$ne"]

    def forget(self, space, ids=None):
        for name in ids or list(self.drawers.get(space, {})):
            self.drawers[space].pop(name, None)

    def meaning(self, texts, kind="passage"):
        rows = []
        for text in texts:
            row = [0.01] * 64
            for word in web._words(text):
                row[sum(map(ord, word)) % 64] += 1
            rows.append(row)
        return rows


PAGE = "Reindeer facts\nReindeer eat lichen in winter. They dig for it with their hooves, up to a metre deep in the snow.\n" + "Filler line about snow. " * 40


class Proof(unittest.TestCase):
    def test_a_quote_must_be_on_the_page(self):
        self.assertTrue(web.says(PAGE, "Reindeer eat lichen in winter."))
        self.assertTrue(web.says("It’s 35 °C — even in   winter", "it's 35 °C - even in winter"))
        self.assertFalse(web.says(PAGE, "Reindeer eat carrots in winter."))
        self.assertFalse(web.says("It is not warm in the hive", "It is warm in the hive"))
        self.assertFalse(web.says(PAGE, "lichen"), "one word proves nothing")
        self.assertFalse(web.says("A thousand reindeer", "thousand reinde"), "no half words")

    def test_only_words_a_reader_would_see(self):
        page = """![A camel](https://x.org/a.png) # Camels
A camel\u2019s gait is a [pace](https://x.org/pace_(gait) "Pace") , with *both* legs moving. [[ 1 ]](https://x.org/#n) [12](https://x.org/#r)
| Speed | | 40 miles \\- a day |"""
        self.assertEqual(web.plain(page), "Camels\nA camel\u2019s gait is a pace, with *both* legs moving.\nSpeed | 40 miles - a day")
        self.assertTrue(web.says(web.plain(page), "a camel's gait is a pace, with both legs moving"))


class Outside(unittest.TestCase):
    """What a machine can reach out there, and what it does when somebody does not answer."""

    def setUp(self):
        self.asked, self.down, self.was = [], [], web._tool
        web._tool = self.tool

    def tearDown(self):
        web._tool = self.was

    def tool(self, server, name, **about):
        self.asked.append(server)
        if server in self.down:
            raise urllib.error.HTTPError(server, 429, "enough", {}, None)
        if server == web.PARALLEL:
            return json.dumps({"results": [{"url": "https://a.org/x", "title": "A", "excerpts": [PAGE]}, {"url": "javascript:alert(1)", "title": "B", "excerpts": [PAGE]}]})
        return f"Title: C\nURL: https://c.org/y\nPublished: N/A\nHighlights:\n{PAGE}\n\n---\n\nTitle: D: the end\nURL: https://d.org/\nHighlights:\nshort"

    def test_the_second_one_steps_in(self):
        self.assertEqual([page["url"] for page in web.search("x", "y")], ["https://a.org/x"], "only real web addresses")
        self.down = [web.PARALLEL]
        pages = web.search("x", "y")
        self.assertEqual([(page["url"], page["title"]) for page in pages], [("https://c.org/y", "C")], "a page that says nothing is left out")
        self.assertIn("lichen", pages[0]["text"])
        self.down = [web.PARALLEL, web.EXA]
        with self.assertRaises(web.WebTrouble):
            web.search("x", "y")
        self.assertEqual(set(self.asked), {web.PARALLEL, web.EXA})


class Waking(unittest.TestCase):
    def test_one_call_goes_ahead_and_nobody_queues_behind_a_line_that_hangs(self):
        calls, hang = [], threading.Event()

        def slow(path, body, patience=12.0):
            calls.append(path)
            hang.wait(2)
            return {"matches": []}

        was, memory._call, memory._line = memory._call, slow, memory._Line()
        try:
            began = time.monotonic()
            with ThreadPoolExecutor(8) as pool:
                got = list(pool.map(lambda n: memory.recall_if_awake("world", "x", patience=0.1), range(8)))
            self.assertLess(time.monotonic() - began, 1)
            self.assertEqual((got, len(calls)), ([[]] * 8, 1))
            hang.set()
            self.assertEqual(memory.recall("world", "x"), [])
            self.assertEqual(len(calls), 2)
        finally:
            memory._call = was


class Stage(unittest.TestCase):
    """A page that says one thing, and a model that claims two."""

    def setUp(self):
        self.memory, self.said = FakeMemory(), []
        self.old = {(m, n): getattr(m, n) for m, n in [(memory, "save"), (memory, "recall"), (memory, "recall_if_awake"), (memory, "warm_up"), (memory, "forget"), (memory, "meaning"), (mind, "think"), (mind, "speak"), (web, "search")]}
        for name in ("save", "recall", "forget", "meaning"):
            setattr(memory, name, getattr(self.memory, name))
        memory.recall_if_awake, memory.warm_up = self.memory.recall, lambda: None
        web.search = lambda query, look_for: [self.page("https://example.org/a")]
        mind.think = self.think
        self.further = False
        self.doubted = lambda user: user.split("Fact: ")[1]

    def tearDown(self):
        for (module, name), was in self.old.items():
            setattr(module, name, was)

    @staticmethod
    def page(url, text=PAGE):
        return {"url": url, "title": "Reindeer", "text": text}

    def think(self, system, user, shape, room=900, warmth=0.2):
        if system is worker.READ:
            return {"facts": [
                {"fact": "Reindeer eat lichen in winter.", "quote": "Reindeer eat lichen in winter."},
                {"fact": "Reindeer love carrots.", "quote": "Reindeer love carrots more than anything."},
            ]}
        if system is worker.DOUBT:
            return {"unproven": "", "fact": self.doubted(user)}
        if system is worker.SAME:
            old, new = user.split("\n\nNew note: ")
            same = [int(line.split(".")[0]) for line in old.split("\n")[1:] if line.split(". ", 1)[1] == new]
            return {"adds": "" if same else "something", "same": same[0] if same else 0}
        if system is worker.NEXT:
            self.asked_next = user
            return {"because_of": [1], "look_for": "Find out more.", "search": "more", "worth_it": self.further}
        raise AssertionError("nobody else should be thinking")


class Machine(Stage):
    def job(self, who="Caspar", space="world"):
        job = worker.Job(who, {"run": "r1", "question": "What do reindeer eat?", "today": "today", "space": space}, lambda kind, **about: self.said.append((kind, about)))
        job.do("Find out what reindeer eat.", "reindeer food")
        return job

    def test_unproven_claims_are_thrown_away(self):
        job = self.job()
        self.assertEqual([thing["text"] for thing in self.memory.drawers["world"].values()], ["Reindeer eat lichen in winter."])
        self.assertEqual(job.dropped, 1)
        self.assertIn("dropped", [kind for kind, _ in self.said])

    def test_a_fact_may_not_say_more_than_its_proof(self):
        self.doubted = lambda user: ""  # the second reading finds nothing proven
        job = self.job()
        self.assertEqual((job.kept, job.dropped), ([], 2))

    def test_nothing_is_learned_twice(self):
        self.job()
        self.said.clear()
        self.job("Melchior")
        self.assertEqual(len(self.memory.drawers["world"]), 1)
        self.assertIn("known", [kind for kind, _ in self.said])

    def test_when_a_page_proves_nothing_it_reads_the_next_one(self):
        web.search = lambda query, look_for: [self.page(f"https://example.org/{n}", PAGE if n == 6 else "Nothing but snow. " * 9) for n in range(8)]
        job = self.job()
        self.assertEqual([fact["url"] for fact in job.kept], ["https://example.org/6"])

    def test_it_reads_what_the_others_found(self):
        self.memory.save("world", [{"_id": "m1", "text": "Reindeer find lichen by smell.", "who": "Melchior", "run": "r1"}])
        self.memory.save("world", [{"_id": "m2", "text": "Reindeer lived in Kent.", "who": "Melchior", "run": "an older one"}])
        self.job()
        self.assertIn("(Melchior) Reindeer find lichen by smell.", self.asked_next)
        self.assertNotIn("Kent", self.asked_next)

    def test_a_wrong_answer_from_the_model_does_not_stop_the_others(self):
        def broken(*_, **__):
            raise mind.MindTrouble("no")

        mind.think = broken
        with self.assertRaises(mind.MindTrouble):
            self.job()
        self.assertIn("trouble", [kind for kind, _ in self.said])


class Whole(Stage):
    """The lead, three machines on real ports, and the public page."""

    def setUp(self):
        super().setUp()
        self.plan = {"fit": "yes", "why_not": "", "question": "What do reindeer eat?", "name": "The Hungry Herd", "about_asker": [], "useful": [], "enough": False, "depends": False,
                     "parts": [{"look_for": f"Find thing {n}.", "search": f"search {n}"} for n in (1, 2, 3)]}
        mind.speak = lambda system, user, room=700, warmth=0.3: iter(["Mostly ", "lichen [1]."])
        self.servers, self.asked_plans = [], []
        SETTINGS["team"] = {who: self.serve(type("D", (worker.Door,), {"who": who})) for who in ("Caspar", "Melchior", "Balthazar")}
        lead.SKY, lead.DESK = lead.Sky(pathlib.Path(tempfile.mkdtemp())), lead.Desk()
        self.home = self.serve(lead.Door)

    def tearDown(self):
        super().tearDown()
        for server in self.servers:
            server.shutdown()
            server.server_close()

    def serve(self, door):
        server = lead.http.server.ThreadingHTTPServer(("127.0.0.1", 0), door)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.servers.append(server)
        return f"http://127.0.0.1:{server.server_port}"

    def think(self, system, user, shape, room=900, warmth=0.2):
        if system is lead.PLAN:
            self.asked_plans.append(user)
            return self.plan
        return super().think(system, user, shape, room, warmth)

    def go(self, path, body=None, cookie=None):
        request = urllib.request.Request(self.home + path, data=None if body is None else json.dumps(body).encode(), headers={"Cookie": cookie} if cookie else {})
        try:
            with urllib.request.urlopen(request, timeout=10) as reply:
                return reply.status, reply.read(), (reply.headers.get("Set-Cookie") or "").split(";")[0]
        except urllib.error.HTTPError as error:
            return error.code, error.read(), None

    def wait_empty(self):
        """The drawers, once a personal question has been cleaned up (that happens right after its last event)."""
        until = time.monotonic() + 2
        while any(things for things in self.memory.drawers.values()) and time.monotonic() < until:
            time.sleep(0.01)
        return self.memory.drawers

    def ask(self, question="What do reindeer eat?", cookie=None):
        _, body, fresh = self.go("/ask", {"question": question}, cookie)
        run = json.loads(body)["id"]
        _, body, _ = self.go("/runs/" + run, cookie=fresh or cookie)
        return run, [json.loads(line) for line in body.splitlines() if line.strip()], fresh or cookie

    def test_a_question_from_start_to_end(self):
        run, events, _ = self.ask()
        kinds = [event["kind"] for event in events]
        self.assertEqual(kinds[:2], ["star", "sent"])
        self.assertEqual(kinds[-1], "done")
        self.assertLess(kinds.index("found"), kinds.index("writing"))
        self.assertEqual(sorted(event["who"] for event in events if event["kind"] == "awake"), ["Balthazar", "Caspar", "Melchior"])
        record = json.loads(self.go("/sky")[1])[0]
        self.assertEqual((record["id"], record["answer"], len(record["cites"])), (run, "Mostly lichen [1].", 1))
        again = lead.Sky(lead.SKY.folder)  # after a restart
        self.assertEqual(again.everything(), lead.SKY.everything())

    def test_the_same_fact_from_three_machines_is_one_star(self):
        _, events, _ = self.ask()
        self.assertEqual(sum(event["kind"] == "found" for event in events), 1)

    def test_a_personal_question_stays_with_the_asker(self):
        self.plan["fit"] = "private"
        run, events, cookie = self.ask()
        self.assertEqual(events[-1]["kind"], "done")
        self.assertEqual(self.go("/runs/" + run)[0], 404, "a stranger must not see it")
        self.assertEqual(json.loads(self.go("/sky")[1]), [])
        self.assertEqual([space for space, things in self.wait_empty().items() if things], [], "not a word of it stays, not even on the desk")
        self.plan["fit"] = "yes"
        _, body, _ = self.go("/ask", {"question": "And in summer?", "after": run}, cookie)
        self.go("/runs/" + json.loads(body)["id"], cookie=cookie)
        self.assertEqual(json.loads(self.go("/sky")[1]), [], "what follows a personal question is personal too")

    def test_a_crash_ends_the_question_and_leaves_nothing_personal(self):
        self.plan["fit"] = "private"

        def broken(*_, **__):
            raise KeyError("something nobody thought of")

        mind.speak = broken
        _, events, _ = self.ask()
        self.assertEqual(events[-1]["kind"], "no")
        self.assertEqual([space for space, things in self.wait_empty().items() if things], [])

    def test_a_refused_question_sends_nobody_out(self):
        self.plan.update(fit="no", why_not="Not that.")
        _, events, _ = self.ask("How do I hurt somebody?")
        self.assertEqual([(event["kind"], event.get("why")) for event in events], [("no", "Not that.")])

    def test_what_you_say_about_yourself_is_yours(self):
        self.plan["about_asker"] = ["Lives in Oslo."]
        run, events, cookie = self.ask()
        self.assertIn("noted", [event["kind"] for event in events])
        self.ask("I live in Oslo. Is there snow?", cookie=cookie)
        self.assertEqual(json.loads(self.go("/me", cookie=cookie)[1]), ["Lives in Oslo."], "said twice, kept once")
        self.assertEqual(json.loads(self.go("/me")[1]), [])
        for text in (self.go("/runs/" + run)[1].decode(), json.dumps(list(lead.SKY.runs.values()))):
            self.assertNotIn("Lives in Oslo.", text, "others can watch the question again, but not what was said about the asker")
        self.plan["about_asker"], self.asked_plans, self.told = [], [], []
        mind.speak = lambda system, user, room=700, warmth=0.3: iter([self.told.append(user) or "Moss [1]."])
        self.ask("Is moss alive?", cookie=cookie)
        self.assertNotIn("Oslo", str(self.asked_plans + self.told), "what is public is planned and answered without knowing the asker")
        seen = len(json.loads(self.go("/sky")[1]))
        self.plan["depends"] = True
        _, events, _ = self.ask("What grows on my balcony?", cookie=cookie)
        self.assertIn("Oslo", self.asked_plans[-1])
        self.assertIn("Oslo", self.told[-1])
        self.assertTrue(events[0]["private"])
        self.assertEqual(len(json.loads(self.go("/sky")[1])), seen, "once they know who is asking, nobody else may see it")
        self.ask("What grows on my balcony?")
        self.assertEqual(len(json.loads(self.go("/sky")[1])), seen + 1, "for a stranger there is nothing to hide")
        self.go("/forget", {}, cookie)
        self.assertEqual(json.loads(self.go("/me", cookie=cookie)[1]), [])

    def test_the_same_question_again_opens_the_answer_that_is_there(self):
        run, _, _ = self.ask("What do reindeer eat?")
        for same in ("what do reindeer eat", "What do  Reindeer eat ?!"):
            self.assertEqual(json.loads(self.go("/ask", {"question": same})[1]), {"id": run, "again": True})
        lead.SKY.runs[run]["record"]["ts"] -= 90000  # yesterday's news
        self.assertNotIn("again", json.loads(self.go("/ask", {"question": "What do reindeer eat?"})[1]))

    def test_enough_in_the_sky_means_nobody_goes_out(self):
        self.ask()
        first = json.loads(self.go("/sky")[1])[0]
        _, events, _ = self.ask("What is lichen for reindeer?")  # goes out, and meets the same fact again
        met = [event["fact"] for event in events if event["kind"] == "known" and event["fact"]]
        self.assertEqual([fact["id"] for fact in met], [first["facts"][0]["id"]])
        second = json.loads(self.go("/sky")[1])[1]
        self.assertEqual((second["facts"], second["cites"]), ([], [first["facts"][0]["id"]]), "an old star carries the new answer")
        self.plan.update(enough=True, useful=[1])
        _, events, _ = self.ask("What do reindeer eat in winter?")
        kinds = [event["kind"] for event in events]
        self.assertIn("enough", kinds)
        self.assertNotIn("sent", kinds)

    def test_one_machine_missing_does_not_stop_the_other_two(self):
        SETTINGS["team"]["Melchior"] = "http://127.0.0.1:9"
        _, events, _ = self.ask()
        self.assertEqual([event["who"] for event in events if event["kind"] == "lost"], ["Melchior"])
        self.assertEqual(events[-1]["kind"], "done")

    def test_when_nobody_can_search_it_says_so(self):
        def busy(query, look_for):
            raise web.WebTrouble("nobody could search: 429")

        web.search = busy
        _, events, _ = self.ask()
        self.assertEqual(events[-1]["kind"], "no")
        self.assertIn("within the hour", events[-1]["why"])

    def test_a_knock_wakes_all_three_but_not_all_the_time(self):
        SETTINGS["team"]["Melchior"] = "http://127.0.0.1:9"
        took = json.loads(self.go("/wake", {})[1])
        self.assertIsNone(took["Melchior"])
        self.assertIsInstance(took["Caspar"], int)
        self.assertEqual(json.loads(self.go("/wake", {})[1]), {})

    def test_limits(self):
        self.assertEqual(self.go("/ask", {"question": "x"})[0], 400)
        self.assertEqual(self.go("/ask", {"question": "x" * 301})[0], 400)
        lead.DESK.count, lead.DESK.day = lead.PER_DAY, lead.datetime.date.today()
        self.assertEqual(self.go("/ask", {"question": "One more?"})[0], 429)

    def test_only_the_page_folder_is_public(self):
        code, page, _ = self.go("/")
        self.assertEqual(code, 200)
        self.assertNotIn(b"HERE", page, "links for a preview are whole")
        for path in ("/../settings.json", "/..%2fsettings.json", "/fonts", "/nothing", "/runs/../../x"):
            self.assertEqual(self.go(path)[0], 404, path)


class Places(unittest.TestCase):
    def test_a_question_lands_beside_the_one_it_is_like(self):
        food, space, bread = [1, 0, 0], [0, 1, 0], [0.9, 0.1, 0]
        others = [(0.0, 0.0, food), (900.0, 0.0, space)]
        x, y = sky.place_question(bread, others)
        self.assertLess(abs(x), 300)

    def test_every_question_has_room_and_the_sky_is_wider_than_high(self):
        others = []
        for n in range(24):
            x, y = sky.place_question([1, n % 5 / 2, n % 3 / 2], others)
            for a, b, _ in others:
                self.assertTrue(abs(x - a) >= sky.WIDE - 20 or abs(y - b) >= sky.TALL - 18, (x, y, a, b))
            others.append((x, y, [1, n % 5 / 2, n % 3 / 2]))
        self.assertLess(max(abs(y) for _, y, _ in others), sky.TALL + 10)
        self.assertLess(max(abs(x) for x, _, _ in others), 1150)

    def test_facts_keep_their_distance(self):
        stars, lines = [(0, 0, [1, 0, 0])], []
        for n in range(14):
            meaning = [1, n / 10, (n % 3) / 5]
            x, y, join = sky.place_fact(meaning, stars, lines)
            self.assertGreaterEqual(min(((x - a) ** 2 + (y - b) ** 2) ** 0.5 for a, b, _ in stars), sky.CLOSE - 0.2)
            stars.append((x, y, meaning))
            lines.append((join, len(stars) - 1))


if __name__ == "__main__":
    unittest.main()
