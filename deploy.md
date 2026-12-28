# Deploying the swarm to Sprites

One-time:
    brew install flyctl && fly auth signup   # or `fly auth login`
    pip install pinecone

Create the index (empty, shared by all sprites):
    python3 -c "
from pinecone import Pinecone
pc = Pinecone(api_key='YOUR_KEY')
pc.create_index(name='hackmas-swarm', dimension=1536, metric='cosine')
print([i.name for i in pc.list_indexes()])"

Create three sprites, each with its role env:
    sprites create sprite-alpha --org personal
    sprites env set SPRITE_NAME=sprite-alpha ROLE=researcher \
      PINECONE_API_KEY=$PINECONE_API_KEY PINECONE_INDEX_HOST=$HOST -s sprite-alpha
    # repeat for sprite-beta (ROLE=worker), sprite-gamma (ROLE=auditor)

Push code + run:
    sprites push sprite-alpha ./    # repeat per sprite
    sprites ssh sprite-alpha -- python3 swarm/worker.py &

Watch the swarm think:
    sprites logs sprite-alpha
