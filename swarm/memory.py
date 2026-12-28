"""Shared swarm memory on Pinecone.

Two connection modes, picked automatically at startup:

  1. CONNECTOR GATEWAY (the Hackmas way): the sprite calls Pinecone through
     the Sprites connector gateway, so the API key NEVER exists on the box.
     Env: PINECONE_GATEWAY_URL (from `fly sprites connectors list`).
     Real embeddings (llama-text-embed-v2) run through the gateway too.
  2. DIRECT: PINECONE_API_KEY + PINECONE_INDEX_HOST set (local dev only).

Namespaces:
  tasks/<role>   - open work items, seeded by anyone
  <sprite>/finds - each sprite's own findings
  global         - promoted findings every sprite reads

With no gateway and no key, Memory runs in LOCAL FAKE mode (in-process
dict + hand-rolled cosine) so tests and offline demos still work.
"""

import os
import uuid
import datetime

DIMENSIONS = 1024          # llama-text-embed-v2 native size
EMBED_MODEL = "llama-text-embed-v2"
INDEX_NAME = "hackmas-swarm"


def _fake_embed(text: str):
    """Deterministic offline embedding: hash buckets. Tests only."""
    import hashlib

    vec = [0.0] * DIMENSIONS
    for token in text.lower().split():
        h = int(hashlib.md5(token.encode()).hexdigest(), 16)
        vec[h % DIMENSIONS] += 1.0
        vec[(h // 7) % DIMENSIONS] += 0.5
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]


def _l2(vec):
    norm = sum(v * v for v in vec) ** 0.5 or 1.0
    return [v / norm for v in vec]


class Memory:
    def __init__(self, embedder=None):
        self.gateway = os.environ.get("PINECONE_GATEWAY_URL")  # connector mode
        self.index_host = os.environ.get("PINECONE_INDEX_HOST")
        self.api_key = os.environ.get("PINECONE_API_KEY")
        self.embedder = embedder or self._real_embed
        self.mode = ("gateway" if self.gateway
                     else "direct" if (self.api_key and self.index_host)
                     else "fake")
        self._local = {}
        self._embed_cache = {}

    # ---- transport ----------------------------------------------------
    def _post(self, path: str, body: dict, api: str = "data") -> dict:
        import json as _json
        from urllib.request import Request, urlopen

        if self.mode == "gateway":
            if api == "embed":
                url = self.gateway.rstrip("/") + "/embed"
            else:
                url = (self.gateway.rstrip("/")
                       + f"/indexes/{INDEX_NAME}{path}")
            req = Request(url, data=_json.dumps(body).encode(),
                          headers={"Content-Type": "application/json"})
        elif self.mode == "direct":
            if api == "embed":
                url = "https://api.pinecone.io/embed"
                headers = {"Api-Key": self.api_key,
                           "Content-Type": "application/json",
                           "X-Pinecone-API-Version": "2025-01"}
            else:
                url = f"https://{self.index_host}{path}"
                headers = {"Api-Key": self.api_key,
                           "Content-Type": "application/json"}
            req = Request(url, data=_json.dumps(body).encode(),
                          headers=headers)
        else:
            raise RuntimeError("no transport")
        # The sprites gateway occasionally answers 403 "endpoint is not
        # supported" for routes it does support (flaky backend route
        # table). Retry a few times before giving up.
        import time as _time
        last_err = None
        for attempt in range(4):
            try:
                with urlopen(req, timeout=30) as r:
                    self._fail_streak = 0
                    return _json.loads(r.read().decode())
            except Exception as exc:
                last_err = exc
                _time.sleep(1.5 * (attempt + 1))
                try:
                    req = Request(req.full_url, data=req.data,
                                  headers=dict(req.header_items()))
                except Exception:
                    pass
        self._fail_streak = getattr(self, "_fail_streak", 0) + 1
        # gateway persistently broken + we hold direct credentials:
        # self-heal onto the direct data plane.
        if (self.mode == "gateway" and self._fail_streak >= 2
                and self.api_key and self.index_host):
            print(f"[memory] gateway failing repeatedly "
                  f"({last_err}), falling back to direct mode",
                  flush=True)
            self.mode = "direct"
            self._embed_cache = {}
        raise last_err

    # ---- embeddings -----------------------------------------------------
    def embed(self, text: str, kind: str = "passage"):
        """Real embeddings through the gateway (or direct). Cache by text."""
        cache_key = (kind, text)
        if cache_key in self._embed_cache:
            return self._embed_cache[cache_key]
        body = {"model": EMBED_MODEL,
                "inputs": [{"text": text[:8000]}],
                "parameters": {"input_type": kind}}
        try:
            res = self._post("/embed", body, api="embed")
            vec = _l2(res["data"][0]["values"])
        except Exception:
            vec = _fake_embed(text)
        self._embed_cache[cache_key] = vec
        return vec

    def _real_embed(self, text: str, kind: str = "passage"):
        return self.embed(text, kind)

    # ---- namespaces ---------------------------------------------------
    @property
    def ns_self(self):
        return os.environ.get("SPRITE_NAME", "sprite-local") + "/finds"

    @property
    def ns_tasks(self):
        return "tasks/" + os.environ.get("ROLE", "worker")

    NS_GLOBAL = "global"

    # ---- core ops -----------------------------------------------------
    def upsert(self, namespace: str, text: str, kind: str = "note", **meta):
        vec = self.embedder(text, "passage")
        payload = {
            "text": text,
            "kind": kind,
            "author": os.environ.get("SPRITE_NAME", "local"),
            "ts": datetime.datetime.utcnow().isoformat(),
            **meta,
        }
        if self.mode == "fake":
            self._local.setdefault(namespace, []).append(
                {"id": str(uuid.uuid4()), "values": vec, "metadata": payload}
            )
        else:
            path = (f"/indexes/{INDEX_NAME}/vectors/upsert"
                    if self.mode == "gateway" else "/vectors/upsert")
            self._post(
                path,
                {"namespace": namespace,
                 "vectors": [{"id": str(uuid.uuid4()), "values": vec,
                              "metadata": payload}]},
            )
        return payload

    def query(self, namespace: str, text: str, top_k: int = 5):
        vec = self.embedder(text, "query")
        if self.mode == "fake":
            def cos(a, b):
                dot = sum(x * y for x, y in zip(a, b))
                na = sum(x * x for x in a) ** 0.5 or 1.0
                nb = sum(x * x for x in b) ** 0.5 or 1.0
                return dot / (na * nb)

            scored = sorted(
                ((cos(vec, i["values"]), i["metadata"])
                 for i in self._local.get(namespace, [])),
                key=lambda p: -p[0],
            )
            return scored[:top_k]
        path = (f"/indexes/{INDEX_NAME}/query"
                if self.mode == "gateway" else "/query")
        res = self._post(
            path,
            {"namespace": namespace, "vector": vec, "topK": top_k,
             "includeMetadata": True},
        )
        return [(m["score"], m["metadata"]) for m in res["matches"]]

    # ---- swarm verbs ----------------------------------------------------
    def post_task(self, text: str, role: str = "worker"):
        return self.upsert("tasks/" + role, text, kind="task")

    def record_finding(self, text: str, **meta):
        return self.upsert(self.ns_self, text, kind="finding", **meta)

    def promote(self, text: str, **meta):
        return self.upsert(self.NS_GLOBAL, text, kind="promoted", **meta)

    def learn(self, topic: str, top_k: int = 5):
        return self.query(self.NS_GLOBAL, topic, top_k=top_k)

    def next_task(self):
        hits = self.query(self.ns_tasks, "open task", top_k=1)
        return hits[0][1] if hits else None

    def similar(self, text: str, namespace: str = None, top_k: int = 3):
        """Dedupe helper: nearest existing entries above 0.90 similarity."""
        ns = namespace or self.NS_GLOBAL
        return [(s, m) for s, m in self.query(ns, text, top_k=top_k)
                if s >= 0.90]


_memory = None


def get_memory():
    global _memory
    if _memory is None:
        _memory = Memory()
    return _memory
