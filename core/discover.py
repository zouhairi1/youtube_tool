"""Find new competitor channels that LOOK LIKE my Best / Good channels.

1. Search YouTube in French AND English, plus the titles of my Best channels' top Shorts
   (channels covering the same topics show up in those results).
2. Drop official / clip / edit channels (no talking = no ideas to extract).
3. Score each channel: how close its titles are to my Best/Good channels' titles (multilingual
   meaning comparison) x how many views it gets."""
import math
import re
import statistics
import time

import numpy as np

from core.dedup import embed
from core.youtube import search_shorts

QUERIES = ["{anime} théorie", "{anime} explication", "le saviez-vous {anime}",
           "{anime} theory shorts", "{anime} explained shorts"]
NOT_A_CREATOR = re.compile(
    r"crunchyroll|netflix|toei|funimation|official|officiel|\bamv\b|edits?\b|\bclips?\b|4k|\bost\b|music|"
    r"ani-one|muse asia|viz media|shueisha", re.I)
TOP_TITLES_PER_ANIME = 5


def _profile(conn, cfg, tier: str) -> np.ndarray | None:
    """Average meaning of the titles of my channels of this tier."""
    titles = [r[0] for r in conn.execute(
        """SELECT v.title FROM videos v JOIN channels c ON c.url = v.channel_url
           WHERE c.tier = ? AND v.anime IS NOT NULL""", (tier,))]
    if len(titles) < 5:
        return None
    vec = embed(cfg, titles).mean(axis=0)
    return vec / np.linalg.norm(vec)


def _queries(conn, anime: str) -> list[str]:
    qs = [q.format(anime=anime) for q in QUERIES]
    # Titles of the most viewed Shorts of my Best channels: similar creators cover the same topics
    qs += [re.sub(r"#\S+", "", r[0]).strip() for r in conn.execute(
        """SELECT v.title FROM videos v JOIN channels c ON c.url = v.channel_url
           WHERE c.tier = 'best' AND v.anime = ? ORDER BY v.views DESC LIMIT ?""",
        (anime, TOP_TITLES_PER_ANIME))]
    return [q for q in dict.fromkeys(qs) if q]


def find_channels(conn, cfg: dict, per_query: int = 25, log=print) -> int:
    known = {r[0] for r in conn.execute("SELECT url FROM channels")}
    known |= {r[0] for r in conn.execute("SELECT url FROM channel_suggestions WHERE status != 'new'")}
    profiles = [(p, w) for p, w in [(_profile(conn, cfg, "best"), 1.0), (_profile(conn, cfg, "good"), 0.9)]
                if p is not None]
    if not profiles:
        log("Tip: refresh your Best/Good channels first, so the search knows what they look like.")
    found = 0
    for a in cfg["anime"]:
        if not a["enabled"]:
            continue
        by_channel: dict[str, list[dict]] = {}
        for q in _queries(conn, a["name"]):
            log(f"Searching: {q}")
            try:
                results = search_shorts(q, per_query)
            except Exception as ex:
                log(f"   !! {ex}")
                continue
            for r in results:
                if r["channel_url"] not in known and not NOT_A_CREATOR.search(r["channel"]):
                    by_channel.setdefault(r["channel_url"], []).append(r)
            time.sleep(2)

        kept = 0
        for url, vids in by_channel.items():
            unique = list({v["title"]: v for v in vids}.values())
            edits = sum(bool(NOT_A_CREATOR.search(v["title"])) for v in unique)
            if len(unique) < 2 or edits > len(unique) / 2:
                continue
            med = int(statistics.median(v["views"] for v in unique))
            sim = None
            if profiles:
                vec = embed(cfg, [v["title"] for v in unique]).mean(axis=0)
                vec /= np.linalg.norm(vec)
                sim = round(max(float(vec @ p) * w for p, w in profiles), 3)
            conn.execute(
                """INSERT INTO channel_suggestions(url, name, anime, videos, median_views, example, similarity)
                   VALUES(?,?,?,?,?,?,?)
                   ON CONFLICT(url) DO UPDATE SET videos=excluded.videos, median_views=excluded.median_views,
                       similarity=excluded.similarity""",
                (url, unique[0]["channel"], a["name"], len(unique), med, unique[0]["title"][:100], sim),
            )
            kept += 1
        conn.commit()
        found += kept
        log(f"   {a['name']}: {kept} channel(s) suggested")
    return found


def suggestion_score(similarity: float | None, median_views: int) -> float:
    """Ranking of the suggestions: looks like my channels first, then views."""
    return (similarity if similarity is not None else 0.5) ** 3 * math.log10(median_views + 10)
