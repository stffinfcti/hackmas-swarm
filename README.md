# Three Wise Machines

Ask something. Three small computers wake up, go looking, and only bring back what they can prove.

**Live: https://sprite-alpha-caqib.sprites.app** · [Film, 51 seconds](docs/film.mp4)

[![A night sky with one constellation, three small computers wearing crowns asleep in the snow, and beside them an answer with its proofs](docs/page.png)](https://sprite-alpha-caqib.sprites.app)

Caspar, Melchior and Balthazar are three Fly Sprites, and they are asleep until somebody asks. Then the question is split in three. Caspar goes for the answer, Melchior for the numbers behind it, Balthazar for the catch. After about nine seconds you get a short answer in which every claim leads to its proof.

In the sky above them, every star is one proven fact and every question is a constellation. Nothing up there is decoration.

## What is unusual about it

**The machines never talk to each other.** They only share a memory. What one of them proves goes into Pinecone, and half a second later the other two can find it there. After the first round each machine reads what the others have put down and decides for itself whether to go further, and where. In the first 22 questions they did that 66 times.

**No proof, no star.** The model has to copy the sentence that proves a fact. Ordinary code, not the model, checks that the sentence really is on the page. Then the model reads a second time, seeing only the sentence and not the page, and cuts the fact down to what it says. In the first 22 questions, 236 facts made it and 8 claims were thrown away because their sentence was not on the page. We then read all 236 once more against their sentences: 4 still say a little more than their proof does.

**Nothing is learned twice.** Before anybody goes out, the lead looks at what the machines have proven before. If that is enough, nobody goes out at all and the answer is there in two seconds.

**It knows you, and only you see that.** Say "I live in Chicago and have a small balcony" once, and it is remembered in a drawer that belongs to your browser alone. A question is always planned without looking into that drawer. Only when the answer depends on who is asking, the drawer is opened, and from that moment the question is private: nobody else sees it, and what was found for it is thrown away afterwards. At first we let the model decide what was private while it could already see the drawer. In 4 of 60 tries something slipped into a public question. Now it cannot, because what is public is written by a model that does not know who asked.

**No machine holds a key.** The memory and the model are both reached through Sprites connectors. Whoever breaks into a machine finds nothing to steal.

## How a question travels

```
you ──> lead (sprite-alpha)                                       Pinecone
         │  what do we know already?                              reads  world, you
         │  split it in three
         ├──> Caspar    (sprite-alpha) ┐
         ├──> Melchior  (sprite-beta)  ├─ search, read, prove     saves  world, desk
         └──> Balthazar (sprite-gamma) ┘  read the others, go on  reads  world, desk
         │  write the answer from the facts alone
         └──> you, and one more constellation
```

- The machines wake up while you are still typing. The page knocks on their doors at the first letter.
- Only the lead may call the other two. There is no password for that: a [service grant](https://docs.fly.io/sprites/sprites-2/internal-network) says which sprite may use which service.
- Everything that happens is an event on a list, streamed to the page as it happens. The list is kept, so every question can be watched again at its real speed. The film is made of those replays.

## How the memory is used

One Pinecone index with one searchable field, `text`. Every search goes by meaning (`llama-text-embed-v2`) and by words at once, joined with rank fusion.

| Namespace | What is in it | Who reads it |
|---|---|---|
| `world` | proven facts with quote, link, finder, time, and which facts led to them | every machine, for every question |
| `desk` | who is looking for what right now, and how each job went | the other machines, so that nobody does the same thing twice |
| `you-…` | what you told them about yourself | only used for you |

The same embeddings place the stars. A question lands next to the older question it is most like, and facts that mean similar things sit close together.

One thing we learned the hard way: closeness does not tell you whether two facts say the same. "Camels walk 20 miles a day" and "camels walk 40 miles a day" are 0.75 alike, and so are real repeats. So Pinecone finds the candidates, and the model answers one question about them: does the new one add anything?

## What we learned about Sprites

For the next person who builds something like this:

- A suspended sprite answers after 1.2 to 1.4 seconds, an awake one after 15 milliseconds. That is why the page knocks early.
- A sprite can have 16 calls to the connector gateway open at once. Everything here together stays under 14.
- About one time in ten, the first call to a Pinecone index after a sleep hangs for 15 seconds, and so does everything sent after it. So the first call goes ahead alone, and whoever can do without the memory carries on without it (`_Line` in `wise/memory.py`).
- Registering a service again does not restart it. `deploy.sh` does.
- Three machines, 22 questions, two and a half minutes awake: $0.0029.

## What it will not do

- **Obey a web page.** What a page says is only ever something to read. The machines call one search service, with another as a spare, and never open a link themselves.
- **Fill a hole with a guess.** The answer is written from the proven facts alone, and it says what could not be found.
- **Run up a bill.** There is a limit per visitor, per day and per moment, and a spending limit on every sprite.

## Run it yourself

You need three sprites, a Pinecone connector, and a connector to any model with an OpenAI-style API that can answer in a JSON schema. There is nothing to install: the machines use Python's standard library only.

```
python3 -m unittest tests.test_wise     # needs no internet, no key and no sprite
cp settings.example.json settings.json  # put your two connector ids in
./deploy.sh
```

| File | What it does |
|---|---|
| `wise/lead.py` | takes the question, splits it, writes the answer, serves the page |
| `wise/worker.py` | one machine: search, read, prove, save, go further |
| `wise/memory.py` | the shared memory |
| `wise/web.py` | searching the web, and checking quotes |
| `wise/mind.py` | the model |
| `wise/sky.py` | where a star goes |
| `page/` | the page, without a framework |
| `film/` | turns kept questions into the film, frame by frame |
| `tools/` | asks a list of questions, and reads every fact against its proof once more |

The model is GLM 5.3 Flash on Fireworks. Search is [Parallel's open search server](https://parallel.ai), with [Exa's](https://exa.ai) as the spare. The typeface is Alegreya by Juan Pablo del Peral, under the SIL Open Font License.
