#!/bin/bash
# Hackmas demo: seed a task, watch two sprites cooperate through the
# global namespace, print the memory trail (who learned what from whom).
set -e
cd "$(dirname "$0")"

export PINECONE_API_KEY="${PINECONE_API_KEY:?set your key first}"
export PINECONE_INDEX_HOST="${PINECONE_INDEX_HOST:?set your index host}"

python3 - <<'EOF'
from memory import Memory
m = Memory()
m.post_task("find the three best arguments that personal agents will replace apps", role="researcher")
m.post_task("draft the agent's bio in one sentence", role="worker")
print("seeded 2 tasks")
EOF

echo "--- sprite A (researcher) ---"
SPRITE_NAME=sprite-alpha ROLE=researcher python3 swarm/worker.py &
A=$!; sleep 25; kill $A 2>/dev/null

echo "--- sprite B (worker), should build on A's promoted finding ---"
SPRITE_NAME=sprite-beta ROLE=worker python3 swarm/worker.py &
B=$!; sleep 40; kill $B 2>/dev/null

echo "--- memory trail: what does global know, and who taught it ---"
python3 - <<'EOF'
from memory import Memory
m = Memory()
for score, meta in m.learn("personal agents", top_k=10):
    print(f"  [{meta['author']}] {meta['text'][:90]}")
EOF
