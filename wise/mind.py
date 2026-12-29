"""The model that does the thinking, reached through a second Fly connector. Again: no key here."""
import json
import threading
import time
import urllib.error
import urllib.request

from . import LINES, SETTINGS

_spent = threading.local()


class MindTrouble(Exception):
    pass


def spent():
    """Tokens this thread has used since the last time somebody asked."""
    used, _spent.tokens = getattr(_spent, "tokens", 0), 0
    return used


def _ask(system, user, room, warmth, **more):
    body = {
        "model": SETTINGS["model_name"],
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "max_tokens": room,
        "temperature": warmth,
        "reasoning_effort": "none",
        **more,
    }
    return urllib.request.urlopen(
        urllib.request.Request(
            SETTINGS["model_url"] + "/chat/completions",
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        ),
        timeout=25,
    )


def _worth_retrying(error):
    return not isinstance(error, urllib.error.HTTPError) or error.code in (408, 429, 500, 502, 503, 504)


def _explain(error):
    if isinstance(error, urllib.error.HTTPError):
        return MindTrouble(f"{error.code}: {error.read().decode(errors='replace')[:300]}")
    return MindTrouble(str(error))


def think(system, user, shape, room=900, warmth=0.2):
    """One answer in the given JSON shape, as a dict."""
    asked = {"type": "json_schema", "json_schema": {"name": "answer", "schema": shape}}
    for pause in (0.5, 1.5, None):
        try:
            with LINES, _ask(system, user, room, warmth, response_format=asked) as reply:
                answer = json.load(reply)
            _spent.tokens = getattr(_spent, "tokens", 0) + answer.get("usage", {}).get("total_tokens", 0)
            return json.loads(answer["choices"][0]["message"]["content"])
        except (OSError, ValueError, KeyError, TypeError) as error:
            if pause is None or not _worth_retrying(error):
                raise _explain(error) from None
        time.sleep(pause)


def speak(system, user, room=700, warmth=0.3):
    """An answer in plain words, piece by piece as the model writes it."""
    for pause in (0.5, 1.5, None):
        begun = False
        try:
            with LINES, _ask(system, user, room, warmth, stream=True) as reply:
                for line in reply:
                    if not line.startswith(b"data: ") or line.strip() == b"data: [DONE]":
                        continue
                    choices = json.loads(line[6:]).get("choices") or [{}]
                    piece = (choices[0].get("delta") or {}).get("content")
                    if piece:
                        begun = True
                        yield piece
            return
        except (OSError, ValueError) as error:
            if begun or pause is None or not _worth_retrying(error):
                raise _explain(error) from None
        time.sleep(pause)
