# Hackmas Swarm

Three Sprites. One shared Pinecone index. No sprite is smart alone; the
swarm is smart because every sprite's findings get promoted to a global
namespace the others build on.

Built for Fly.io Hackmas 2026 (personal agent on a Sprite + connectors).

## Architecture

    sprite-alpha (researcher)  ──writes──▶  alpha/finds
    sprite-beta  (worker)      ──writes──▶  beta/finds
    sprite-gamma (auditor)     ──writes──▶  gamma/finds
            │                                   │
            └────── promotes ──────▶  global  ◀────── reads ──┘
                                    (everyone learns
                                     what everyone found)

The Pinecone index IS the message bus: task queue in tasks/<role>,
findings per-sprite, shared brain in `global`.

Embeddings are Pinecone's hosted llama-text-embed-v2 (1024d) — real
semantic search, no local model. In connector mode the /embed call runs
through the Sprites gateway too, so the sprite holds zero credentials.

## Transport, in order of preference

1. Sprites connector gateway (keyless): sprites call Pinecone and its
   hosted embedding model through http://sprite.internal/... — the API
   key lives in the Fly dashboard, never on the box. This is the
   Hackmas-native mode.
2. Direct (fallback): with PINECONE_API_KEY + PINECONE_INDEX_HOST set,
   sprites self-heal onto the direct data plane if the gateway is
   having a moment. The fallback is automatic and logged.
3. Offline fake (tests): hash-bucket embeddings + in-process cosine,
   so `python3 tests/test_memory.py` needs no account at all.

## Run the demo (needs a Pinecone key + index)

    export PINECONE_API_KEY=... PINECONE_INDEX_HOST=...
    ./demo.sh

## Tests (offline, no account needed)

    python3 tests/test_memory.py

## Deploy to Sprites

See deploy.md for the exact `sprites` commands (3 sprites, env per
sprite, first-run index bootstrap).
