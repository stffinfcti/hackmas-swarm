"""The memory all three machines share: one Pinecone index, reached through Fly's connector.

There is no key in this file, in the environment or on the disk. Every call goes to the
sprite's own gateway, and Fly adds the key outside the machine.

The drawers (namespaces) in the index:
  world      facts somebody proved, each with its source and the sentence that proves it
  desk       who is looking for what right now, and how every job went
  you-<id>   what one visitor told us about themselves; only read for that visitor
"""
import json
import threading
import time
import urllib.error
import urllib.request

from . import LINES, SETTINGS

WORLD, DESK = "world", "desk"
HEADERS = {"Content-Type": "application/json", "X-Pinecone-Api-Version": "2026-10"}


class MemoryTrouble(Exception):
    pass


def _call(path, body, patience=12.0):
    data, until = json.dumps(body).encode(), time.monotonic() + patience
    for pause in (0.3, 0.8, None):
        request = urllib.request.Request(SETTINGS["pinecone_url"] + path, data=data, headers=HEADERS)
        try:
            with LINES, urllib.request.urlopen(request, timeout=max(0.2, until - time.monotonic())) as reply:
                text = reply.read()
                return json.loads(text) if text.strip() else {}
        except urllib.error.HTTPError as error:
            said = error.read().decode(errors="replace")[:300]
            if error.code == 404 and "amespace" in said:
                return {}  # nobody has put anything in this drawer yet
            if pause is None or error.code not in (429, 500, 502, 503, 504) or time.monotonic() + pause > until:
                raise MemoryTrouble(f"{error.code} on {path}: {said}") from None
        except OSError as error:
            if pause is None or time.monotonic() + pause > until:
                raise MemoryTrouble(f"{error} on {path}") from None
        time.sleep(pause)


class _Line:
    """After a sprite has slept, about one time in ten its first call to an index hangs for 15 seconds
    inside Fly's gateway, and so does every other call made meanwhile. A sprite may have only 16 calls
    open, so they would all be stuck. Here one call goes ahead alone. Whoever can do without the
    memory goes on without it, and the others wait."""

    def __init__(self):
        self.lock, self.open, self.used = threading.Lock(), threading.Event(), 0.0

    def ready(self, patience):
        with self.lock:
            now = time.time()  # not monotonic: this clock also counts the time asleep
            if self.open.is_set() and now - self.used > 25:
                self.open.clear()
            if not self.open.is_set() and now - self.used > 25:
                threading.Thread(target=self.try_it, daemon=True).start()
            self.used = now
        if not self.open.wait(patience):
            raise MemoryTrouble("the memory is still waking up")

    def try_it(self):
        search = {"score_by": [{"type": "text", "fields": ["text"], "query": "good morning"}], "top_k": 1}
        try:
            _call(_drawer(DESK) + "/search", search, 20)
        except MemoryTrouble:
            pass  # the next call will say what is wrong
        self.open.set()


_line = _Line()


def _ask(path, body, patience):
    began = time.monotonic()
    _line.ready(patience)
    return _call(path, body, max(0.5, patience - (time.monotonic() - began)))


def _drawer(space):
    return f"/indexes/{SETTINGS['index']}/namespaces/{space}/documents"


def save(space, things):
    """things: a list of {"_id", "text", ...}. Pinecone turns the text into meaning by itself."""
    if things:
        _ask(_drawer(space) + "/upsert", {"documents": things}, 20)


def recall(space, about, limit=8, where=None, patience=12.0):
    """Search by meaning and by words at once. `near` is how close the meaning is, from -1 to 1."""
    body = {
        "score_by": [
            {"type": "embed", "fields": ["text"], "query": about},
            {"type": "text", "fields": ["text"], "query": about},
        ],
        "fusion": {"type": "rrf", "include_scores": True},
        "top_k": limit,
        "include_fields": ["*"],
    }
    if where:
        body["filter"] = where
    found = []
    for match in _ask(_drawer(space) + "/search", body, patience).get("matches", []):
        by_meaning = (match.get("_clauses") or [None])[0] or {}
        thing = {name: value for name, value in match.items() if not name.startswith("_")}
        found.append({**thing, "id": match["_id"], "near": by_meaning.get("score", 0.0)})
    return found


def recall_if_awake(space, about, limit=8, patience=1.5):
    """For things that are good to know but not worth waiting for."""
    try:
        return recall(space, about, limit, patience=patience)
    except MemoryTrouble:
        return []


def later(job, *about):
    """For what must be done but nobody has to wait for."""
    threading.Thread(target=job, args=about, daemon=True).start()


def warm_up():
    """Somebody is about to need the memory."""
    try:
        _line.ready(20)
    except MemoryTrouble:
        pass


def forget(space, ids=None):
    """Throw away some things, or everything in the drawer."""
    _ask(_drawer(space) + "/delete", {"ids": ids} if ids else {"delete_all": True}, 20)


def meaning(texts, kind="passage"):
    """The numbers Pinecone's model gives a text. The page uses them to place stars in the sky."""
    body = {
        "model": "llama-text-embed-v2",
        "parameters": {"input_type": kind, "truncate": "END"},
        "inputs": [{"text": text} for text in texts],
    }
    return [row["values"] for row in _call("/embed", body)["data"]]
