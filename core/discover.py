"""Find new competitor channels: search YouTube for '<anime> shorts', keep channels that get views."""
import statistics
import time

from core.youtube import search_shorts

QUERIES = ["{anime} shorts", "{anime} theory shorts", "{anime} explained shorts"]


def find_channels(conn, cfg: dict, per_query: int = 40, log=print) -> int:
    known = {r[0] for r in conn.execute("SELECT url FROM channels")}
    known |= {r[0] for r in conn.execute("SELECT url FROM channel_suggestions WHERE status != 'new'")}
    found = 0
    for a in cfg["anime"]:
        if not a["enabled"]:
            continue
        by_channel: dict[str, list[dict]] = {}
        for q in QUERIES:
            log(f"Searching: {q.format(anime=a['name'])}")
            try:
                results = search_shorts(q.format(anime=a["name"]), per_query)
            except Exception as ex:
                log(f"   !! {ex}")
                continue
            for r in results:
                if r["channel_url"] not in known:
                    by_channel.setdefault(r["channel_url"], []).append(r)
            time.sleep(cfg["request_pause_seconds"])
        # A real competitor shows up with 2+ Shorts on this anime, and gets views
        for url, vids in by_channel.items():
            unique = {v["title"]: v for v in vids}.values()
            if len(unique) < 2:
                continue
            med = int(statistics.median(v["views"] for v in unique))
            conn.execute(
                """INSERT INTO channel_suggestions(url, name, anime, videos, median_views, example)
                   VALUES(?,?,?,?,?,?)
                   ON CONFLICT(url) DO UPDATE SET videos=excluded.videos, median_views=excluded.median_views""",
                (url, next(iter(unique))["channel"], a["name"], len(unique), med, next(iter(unique))["title"][:100]),
            )
            found += 1
        conn.commit()
        log(f"   {a['name']}: {sum(1 for v in by_channel.values() if len(v) >= 2)} channel(s) suggested")
    return found
