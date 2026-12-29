"""Asks the page a list of questions, two at a time, the way visitors would.

python3 tools/ask.py https://your-lead.sprites.app tools/questions.txt [folder for the event lists]
"""
import concurrent.futures as cf
import json
import pathlib
import sys
import time
import urllib.error
import urllib.request


def go(path, body=None, cookie=None):
    data = None if body is None else json.dumps(body).encode()
    head = {"Content-Type": "application/json", **({"Cookie": cookie} if cookie else {})}
    return urllib.request.urlopen(urllib.request.Request(BASE + path, data=data, headers=head), timeout=90)


def ask(question):
    try:
        woke = json.load(go("/wake", {}))
        time.sleep(3)  # somebody would still be typing
        reply = go("/ask", {"question": question})
        cookie = (reply.headers.get("Set-Cookie") or "").split(";")[0]
        run = json.load(reply)["id"]
        events = [json.loads(line) for line in go("/runs/" + run, None, cookie) if line.strip()]
    except urllib.error.HTTPError as e:
        return f"## {question}\n   {e.code} {e.read()[:200].decode(errors='replace')}"
    except OSError as e:
        return f"## {question}\n   {e}"
    if KEEP:
        (KEEP / (run + ".json")).write_text(json.dumps({"id": run, "question": question, "woke": woke, "events": events}))
    kinds = [e["kind"] for e in events]
    further = sum(e["kind"] == "search" and bool(e["because"]) for e in events)
    trouble = [str(e.get("what") or e.get("why")) for e in events if e["kind"] in ("trouble", "lost", "no")]
    answer = "".join(e["piece"] for e in events if e["kind"] == "text")
    return (f"## {question}  [{run}]\n   {events[-1]['t'] / 1000:.1f} s, {kinds.count('found')} proven, {kinds.count('dropped')} thrown away, "
            f"{kinds.count('known')} known already, {further} followed up{'  TROUBLE ' + ' | '.join(trouble)[:300] if trouble else ''}\n   {answer}")


if __name__ == "__main__":
    BASE, KEEP = sys.argv[1].rstrip("/"), pathlib.Path(sys.argv[3]) if len(sys.argv) > 3 else None
    if KEEP:
        KEEP.mkdir(parents=True, exist_ok=True)
    questions = [line.strip() for line in open(sys.argv[2]) if line.strip()]
    with cf.ThreadPoolExecutor(2) as pool:
        for result in pool.map(ask, questions):
            print(result, flush=True)
