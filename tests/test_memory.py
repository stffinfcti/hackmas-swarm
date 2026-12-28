"""Offline tests for the memory module - no network, no pinecone account."""

import os
import sys
import pathlib

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "swarm"))
os.environ.pop("PINECONE_API_KEY", None)  # force local fake mode
os.environ["SPRITE_NAME"] = "sprite-test"

from memory import Memory, _fake_embed  # noqa: E402


def test_embed_is_deterministic():
    a = _fake_embed("agents sharing one index")
    b = _fake_embed("agents sharing one index")
    assert a == b and abs(sum(x * x for x in a) - 1) < 0.01


def test_namespaces_are_isolated():
    m = Memory()
    m.upsert("alpha/finds", "the answer is 42", kind="finding")
    hits = m.query("beta/finds", "the answer is 42", top_k=5)
    assert hits == [], "namespace isolation broken: alpha leak into beta"


def test_promote_and_learn():
    m = Memory()
    m.promote("sprite-test found that sprites wake with memory intact")
    hits = m.learn("sprite memory", top_k=3)
    assert hits and "memory intact" in hits[0][1]["text"]
    assert hits[0][1]["author"] == "sprite-test"


def test_task_queue():
    os.environ["ROLE"] = "researcher"
    m = Memory()
    m.post_task("research why toast lands butter side down", role="researcher")
    task = m.next_task()
    assert task and "toast" in task["text"]


if __name__ == "__main__":
    test_embed_is_deterministic()
    test_namespaces_are_isolated()
    test_promote_and_learn()
    test_task_queue()
    print("ALL TESTS PASS (offline mode)")
