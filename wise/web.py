"""The way out to the web: find pages, and check that a quote is really there.

A machine asks one of two open search servers made for agents. Neither needs an account or a key,
and both send back the passages of each page that have to do with the search. These two addresses
are the only ones a machine ever calls: it never opens a link from the web by itself.
"""
import json
import re
import unicodedata
import urllib.parse
import urllib.request

PARALLEL, EXA = "https://mcp.parallel.ai/mcp", "https://mcp.exa.ai/mcp"
AGENT = "ThreeWiseMachines/1.0"
ROOM = 6000  # characters of one page the model gets to see


class WebTrouble(Exception):
    pass


def _tool(server, name, **about):
    """One call to a tool of an MCP server. Returns the text it answers with."""
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": about}}
    kinds = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream", "User-Agent": AGENT}
    request = urllib.request.Request(server, data=json.dumps(call).encode(), headers=kinds)
    with urllib.request.urlopen(request, timeout=7) as reply:
        said = reply.read(3_000_000).decode("utf-8", "replace")
    if not said.lstrip().startswith("{"):  # it may also come as a stream of events
        said = [line[5:] for line in said.splitlines() if line.startswith("data:")][-1]
    answer = json.loads(said)["result"]
    if answer.get("isError"):
        raise WebTrouble(answer["content"][0]["text"][:200])
    return answer["content"][0]["text"]


def _parallel(query, look_for):
    rows = json.loads(_tool(PARALLEL, "web_search", objective=look_for, search_queries=[query]))["results"]
    return [(row["url"], row.get("title") or "", "\n".join(row.get("excerpts") or [])) for row in rows]


def _exa(query, look_for):
    pages = []
    for block in _tool(EXA, "web_search_exa", query=query, objective=look_for, numResults=8).split("\n\n---\n\n"):
        head, _, text = block.partition("\nHighlights:\n")
        about = dict(line.split(": ", 1) for line in head.splitlines() if ": " in line)
        pages.append((about["URL"], about.get("Title", ""), text))
    return pages


def search(query, look_for):
    """[{"url", "title", "text"}], best first. The text is what the page says about the search, word for word."""
    trouble = None
    for ask in (_parallel, _exa):
        try:
            pages = [{"url": url, "title": plain(title), "text": plain(text)[:ROOM]} for url, title, text in ask(query[:200], look_for[:300])]
            pages = [page for page in pages if page["url"].startswith("http") and len(page["text"]) > 80]
            if pages:
                return pages
        except (OSError, ValueError, KeyError, IndexError, TypeError, WebTrouble) as error:  # busy, gone, or changed its mind
            trouble = error
    raise WebTrouble(f"nobody could search: {trouble}")


def site(url):
    host = urllib.parse.urlsplit(url).hostname or ""
    return host[4:] if host.startswith("www.") else host


def plain(text):
    """Pages arrive as Markdown. This leaves the words and takes out the addresses and the signs."""
    address = r"\((?:[^()]|\([^()]*\))*\)"
    text = re.sub(r"!\[[^\]]*\]" + address, " ", text)  # pictures
    text = re.sub(r"\[\[[^\]]*\]\]" + address + r"|\[[\d\s,\u2013-]+\]" + address, "", text)  # footnote numbers
    for _ in range(2):  # links, also around a picture
        text = re.sub(r"\[([^\[\]]*)\]" + address, r"\1", text)
    text = re.sub(r"</?[a-zA-Z][^<>]*>|\*\*|__|`|^\s*#+ ", "", text, flags=re.M)
    text = re.sub(r"\\([^\w\s])", r"\1", text)
    text = re.sub(r"[ \t\u00a0]+([,.;:!?)\u2019])", r"\1", text)
    lines = (" ".join(re.sub(r"(\s*\|\s*)+", " | ", line).split()).strip("| ") for line in text.split("\n"))
    return "\n".join(line for line in lines if line)


def _words(text):
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKD", text).lower())


def says(text, quote):
    """Is this quote on the page, word for word? Spaces, quote marks and dashes may differ."""
    wanted = " ".join(_words(quote))
    return len(wanted) >= 12 and f" {wanted} " in f" {' '.join(_words(text))} "
