"""Reads every fact in the sky against its own proof once more, and says which ones claim more than their quote.

It does not know how the machines came to a fact, and it is asked differently from the check they use themselves.
Run it on the lead, where the model can be reached:
    fly sprites exec -o your-org -s sprite-alpha -- sh -c 'cd three-wise-machines && python3 -' < tools/judge.py
"""
import concurrent.futures as cf
import glob
import json
import os
import sys
from collections import Counter

sys.path.insert(0, os.getcwd())
from wise import mind  # noqa: E402

VERDICT = {"type": "object", "properties": {"missing": {"type": "string"}, "proven": {"type": "boolean"}}, "required": ["missing", "proven"]}
JUDGE = (
    'Does the proof (a quote and the title of its page) say what the fact says? JSON: "missing": a claim inside the fact that is not in '
    'the quote or the title, in a few words, or "". Judge only what the fact says, not what else one might want to know. Tidier wording, '
    'converted units, and naming the subject from the title are fine. "proven": false only when something that matters is missing.'
)


def judge(fact):
    return mind.think(JUDGE, f"Page title: {fact['title']}\nQuote: \"{fact['quote']}\"\nFact: {fact['text']}", VERDICT, 150, 0)


kept = [json.load(open(name)) for name in glob.glob(os.path.expanduser("~/wise-sky/*.json"))]
facts = [(run["record"]["question"], fact) for run in kept for fact in run["record"]["facts"]]
with cf.ThreadPoolExecutor(6) as pool:
    verdicts = list(pool.map(lambda x: judge(x[1]), facts))
weak = [(question, fact, verdict) for (question, fact), verdict in zip(facts, verdicts) if not verdict["proven"]]
kinds = Counter(event["kind"] for run in kept for event in run["events"])
took = sorted(run["record"]["ms"] / 1000 for run in kept if run["record"]["facts"])

print(f"{len(kept)} questions, {len(facts)} facts, {len(weak)} say more than their proof")
print(f"{kinds['read']} pages read, {kinds['dropped']} claims thrown away, {kinds['known']} known already, {kinds['trouble']} troubles")
if took:
    print(f"{took[len(took) // 2]:.1f} seconds in the middle, {took[-1]:.1f} at worst, {sum(run['record']['tokens'] for run in kept) // len(kept)} tokens a question")
for question, fact, verdict in weak:
    print(f"\n- {question}\n  fact   {fact['text']}\n  quote  {fact['quote'][:300]}\n  misses {verdict['missing']}")
