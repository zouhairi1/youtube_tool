"""Real canon facts from the Fandom wikis (free MediaWiki API, no key)."""
import json
import re

import mwparserfromhell
import requests

HEADERS = {"User-Agent": "NerdUncoveredScriptTool/1.0 (personal use)"}


def _api(base: str, **params) -> dict:
    params.update(format="json", formatversion=2)
    r = requests.get(f"{base}/api.php", params=params, headers=HEADERS, timeout=20)
    r.raise_for_status()
    return r.json()


def search(base: str, query: str, limit: int = 3) -> list[str]:
    data = _api(base, action="query", list="search", srsearch=query, srlimit=limit)
    return [h["title"] for h in data.get("query", {}).get("search", [])]


def page_text(base: str, title: str) -> str:
    data = _api(base, action="parse", page=title, prop="wikitext", redirects=1)
    wikitext = data.get("parse", {}).get("wikitext", "")
    text = mwparserfromhell.parse(wikitext).strip_code()
    text = re.sub(r"\n{2,}", "\n", text)
    return re.sub(r"[ \t]+", " ", text)


def facts_for_topic(cfg: dict, anime: str, idea: str, characters: list[str], max_chars: int = 6000) -> str:
    """Paragraphs from the anime's wiki that mention the topic's characters/keywords."""
    base = cfg.get("wikis", {}).get(anime)
    if not base:
        return ""
    titles: list[str] = []
    for name in characters[:3]:
        titles += search(base, name, limit=1)
    if not titles:
        titles = search(base, idea, limit=2)
    keywords = {w.lower() for name in characters for w in name.split() if len(w) > 2}
    keywords |= {w.lower() for w in re.findall(r"[A-Za-z]{5,}", idea)}

    chunks, seen = [], set()
    for title in dict.fromkeys(titles):  # unique, keep order
        try:
            text = page_text(base, title)
        except Exception:
            continue
        paras = [p.strip() for p in text.split("\n") if len(p.strip()) > 80]
        # Most relevant paragraphs first: the ones that mention the most keywords
        paras.sort(key=lambda p: -sum(k in p.lower() for k in keywords))
        for p in paras[:12]:
            if p not in seen:
                seen.add(p)
                chunks.append(f"[{title}] {p}")
    return "\n".join(chunks)[:max_chars]


def characters_list(raw: str | None) -> list[str]:
    try:
        return [c for c in json.loads(raw or "[]") if isinstance(c, str)]
    except json.JSONDecodeError:
        return []
