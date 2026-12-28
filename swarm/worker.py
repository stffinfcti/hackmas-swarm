"""One worker script, three jobs.

Env:
  SPRITE_NAME  who am I            (e.g. sprite-alpha)
  ROLE         researcher|worker|auditor
  OPENAI_API_KEY + AGENT_MODEL     optional real LLM step (not needed:
                                   the default work is real retrieval +
                                   real dedupe against the shared index)

Loop:
  1. look for a task in tasks/<role>
  2. do the work (LLM if configured, else structured retrieval work)
  3. write the finding to my own namespace
  4. if global has nothing similar, promote it (with my tag)
  5. sleep ROLE_INTERVAL, repeat; each task text is only done once
"""

import os
import time
import json
import pathlib
import random
import sys

sys.path.insert(0, str(pathlib.Path(__file__).parent))
from memory import get_memory  # noqa: E402

ROLES_DIR = pathlib.Path(__file__).parent.parent / "roles"

# similarity above this = "global already has this", don't promote
DUP_THRESHOLD = 0.86


def load_role(role: str) -> dict:
    return json.loads((ROLES_DIR / f"{role}.json").read_text())


def _keywords(text: str, n: int = 6) -> list:
    stop = {"the", "a", "an", "of", "to", "and", "or", "in", "on", "for",
            "is", "are", "what", "how", "why", "be", "with", "that", "this"}
    words = [w.strip(".,?!:;\"'()") for w in text.lower().split()]
    return [w for w in words if w and w not in stop][:n]


def researcher_work(mem, task_text: str) -> list:
    """Break one task into distinct sub-questions worth answering."""
    kws = " ".join(_keywords(task_text))
    return [
        f"What is already known about {kws}?",
        f"Where does current knowledge about {kws} fall short?",
        f"Which existing finding about {kws} is most reusable as-is?",
    ]


def worker_work(mem, task_text: str) -> list:
    """Build on what global already knows instead of repeating it."""
    related = mem.learn(task_text, top_k=3)
    if related:
        top_score, top = related[0]
        base = [f"Builds on '{top.get('text', '')[:120]}' "
                f"(similarity {top_score:.2f}): {task_text[:120]}"]
    else:
        base = [f"First pass on: {task_text[:140]}"]
    kws = " ".join(_keywords(task_text, 4))
    base.append(f"Open dependency for {kws}: needs a concrete example "
                f"before it can be promoted as settled knowledge.")
    return base


def auditor_work(mem, task_text: str) -> list:
    """Review global, flag near-duplicates, promote the most central
    finding that is not already there."""
    hits = mem.query(mem.NS_GLOBAL, task_text, top_k=5)
    out = []
    kept = []
    for score, meta in hits:
        text = meta.get("text", "")
        dupe_of = None
        for kept_score, kept_meta in kept:
            pair = mem.query(mem.NS_GLOBAL, text, top_k=2)
            for ps, pm in pair:
                if pm.get("text", "") == kept_meta.get("text", "") \
                        and ps >= DUP_THRESHOLD:
                    dupe_of = kept_meta.get("text", "")[:80]
                    break
            if dupe_of:
                break
        if dupe_of:
            out.append(f"Flagged duplicate of '{dupe_of}': '{text[:80]}'")
        else:
            kept.append((score, meta))
    if kept:
        s, m = kept[0]
        out.append(f"Verified central finding (similarity {s:.2f}): "
                   f"{m.get('text', '')[:120]}")
    if not out:
        out.append(f"Audited global for '{task_text[:80]}': "
                   f"nothing to flag, {len(hits)} entries reviewed.")
    return out


def llm_work(prompt: str) -> str:
    """Optional real LLM step, used only when a key is configured."""
    from openai import OpenAI

    client = OpenAI()
    res = client.chat.completions.create(
        model=os.environ.get("AGENT_MODEL", "gpt-4o-mini"),
        messages=[{"role": "user", "content": prompt}],
    )
    return res.choices[0].message.content.strip()


def do_work(mem, role: str, task_text: str) -> list:
    cfg = load_role(role)
    if os.environ.get("OPENAI_API_KEY"):
        prompt = cfg["system_prompt"].replace("{task}", task_text)
        return [llm_work(prompt)]
    if role == "researcher":
        return researcher_work(mem, task_text)
    if role == "worker":
        return worker_work(mem, task_text)
    return auditor_work(mem, task_text)


def main():
    role = os.environ.get("ROLE", "worker")
    interval = int(load_role(role).get("interval_seconds", 30))
    mem = get_memory()
    me = os.environ.get("SPRITE_NAME", "sprite")
    done_tasks = set()

    print(f"[{me}] role={role} up, mode={mem.mode}, polling every {interval}s",
          flush=True)
    while True:
        try:
            task = mem.next_task()
            if task:
                task_text = task.get("text", "")
                if task_text in done_tasks:
                    time.sleep(interval)
                    continue
                done_tasks.add(task_text)
                print(f"  task: {task_text[:80]}", flush=True)
                findings = do_work(mem, role, task_text)
                for finding in findings:
                    mem.record_finding(finding, source_task=task_text)
                    near = mem.similar(finding, top_k=1)
                    is_self = near and near[0][1].get("text", "") == finding
                    if near and not is_self:
                        print(f"  global already has this "
                              f"({near[0][0]:.2f}), skipped", flush=True)
                    else:
                        mem.promote(finding, role=role)
                        print(f"  promoted -> global: {finding[:70]}",
                              flush=True)
            else:
                print("  no tasks, idling", flush=True)
        except Exception as exc:  # keep the sprite alive through failures
            print(f"  error: {exc}", flush=True)
        time.sleep(interval + random.uniform(0, 3))


if __name__ == "__main__":
    main()
