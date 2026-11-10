"""Phase 3: transcripts -> English topics -> remove repeats -> ranked list.

Usage:  .venv\\Scripts\\python.exe find_topics.py
"""
import statistics
from datetime import date

from core.config import load_config
from core.db import connect
from core.dedup import best_match, embed, from_blob, to_blob, topic_text
from core.performance import type_factors
from core.settings import apply as apply_settings
from core.topics import extract_topic


def extract_missing(conn, cfg):
    """Read every transcript that has no topic yet (mine + competitors)."""
    rows = conn.execute(
        """SELECT v.video_id, v.title, v.anime, t.text FROM videos v
           JOIN transcripts t ON t.video_id = v.video_id
           LEFT JOIN topics tp ON tp.video_id = v.video_id
           WHERE tp.video_id IS NULL AND t.source != 'none'"""
    ).fetchall()
    print(f"Reading {len(rows)} transcripts...")
    for i, r in enumerate(rows, 1):
        try:
            tp = extract_topic(cfg, r["title"], r["text"], r["anime"])
        except Exception as ex:
            print(f"   !! {r['video_id']}: {ex}")
            continue
        vec = embed(cfg, [topic_text(tp["anime"], tp["idea"], tp["characters"])])[0]
        conn.execute(
            "INSERT INTO topics(video_id, anime, idea, characters, type, angle, embedding) VALUES(?,?,?,?,?,?,?)",
            (r["video_id"], tp["anime"], tp["idea"], tp["characters"], tp["type"], tp["angle"], to_blob(vec)),
        )
        conn.commit()
        print(f"   {i}/{len(rows)} [{tp['anime'] or '-'}] {tp['idea']}")


def mark_repeats(conn, cfg):
    """Competitor topics too close to my Shorts / my scripts / a better competitor video."""
    threshold = cfg["dedup_threshold"]
    rows = conn.execute(
        """SELECT tp.*, v.title, v.views, c.is_mine FROM topics tp
           JOIN videos v ON v.video_id = tp.video_id
           JOIN channels c ON c.url = v.channel_url"""
    ).fetchall()
    mine = [(f"MY SHORT: {r['idea']}", from_blob(r["embedding"])) for r in rows if r["is_mine"]]
    scripts = conn.execute("SELECT anime, voiceover FROM scripts WHERE status != 'rejected'").fetchall()
    if scripts:
        vecs = embed(cfg, [f"{s['anime']}: {s['voiceover'][:300]}" for s in scripts])
        mine += [(f"MY SCRIPT: {s['voiceover'][:60]}", v) for s, v in zip(scripts, vecs)]

    kept: list[tuple[str, object]] = []
    competitors = sorted((r for r in rows if not r["is_mine"]), key=lambda r: -(r["views"] or 0))
    for r in competitors:
        if r["status"] in ("used", "skipped"):
            continue
        vec = from_blob(r["embedding"])
        label, sim = best_match(vec, mine)
        status = "done_by_me" if sim >= threshold else "new"
        if status == "new":
            # Same idea from another competitor: keep only the most viewed one.
            dup_label, dup_sim = best_match(vec, kept)
            if dup_sim >= threshold:
                status, label, sim = "duplicate", dup_label, dup_sim
            else:
                kept.append((f"{r['video_id']}: {r['idea']}", vec))
        conn.execute(
            "UPDATE topics SET status=?, similar_to=?, similarity=? WHERE video_id=?",
            (status, label, round(sim, 3), r["video_id"]),
        )
    for r in rows:
        if r["is_mine"]:
            conn.execute("UPDATE topics SET status='mine' WHERE video_id=?", (r["video_id"],))
    conn.commit()


def ranked_topics(conn, cfg) -> list[dict]:
    """New topics for checked anime, best first (views / channel median views)."""
    enabled = {a["name"] for a in cfg["anime"] if a.get("enabled", True)}
    medians = {}
    for ch in conn.execute("SELECT DISTINCT channel_url FROM videos").fetchall():
        views = [r[0] or 0 for r in conn.execute("SELECT views FROM videos WHERE channel_url=?", (ch[0],))]
        medians[ch[0]] = max(statistics.median(views), 1) if views else 1
    rows = conn.execute(
        """SELECT tp.video_id, tp.anime, tp.idea, tp.type, tp.angle, tp.similar_to, tp.similarity,
                  v.title, v.views, v.channel_url, v.upload_date, c.name AS channel, c.tier
           FROM topics tp JOIN videos v ON v.video_id = tp.video_id
           JOIN channels c ON c.url = v.channel_url
           WHERE tp.status = 'new'"""
    ).fetchall()
    max_age = int(cfg.get("max_topic_age_days") or 0)
    filters = cfg.get("filters", {})
    avoid = [w.lower() for w in filters.get("avoid_words", []) if w.strip()]
    if filters.get("skip_live_action"):
        avoid += ["live action", "live-action", "netflix"]
    boost = type_factors(conn)  # what works on MY channel (needs 3+ of my Shorts per type)
    out = []
    for r in rows:
        if r["anime"] not in enabled:
            continue
        text = f"{r['idea']} {r['title']}".lower()
        if any(w in text for w in avoid):
            continue
        d = dict(r)
        d["age_days"] = _age_days(r["upload_date"])
        if max_age and d["age_days"] is not None and d["age_days"] > max_age:
            continue
        d["outlier"] = round((r["views"] or 0) / medians[r["channel_url"]], 2)
        d["fit"] = round(boost.get(r["type"], 1.0), 2)
        d["fresh"] = _freshness(d["age_days"])
        d["score"] = round(d["outlier"] * d["fit"] * d["fresh"] * TIER_BOOST.get(r["tier"], 1.0), 2)
        out.append(d)
    return sorted(out, key=lambda d: -d["score"])


TIER_BOOST = {"best": 1.3, "good": 1.1}  # my own ranking of competitor channels


def _age_days(upload_date: str | None) -> int | None:
    try:
        return (date.today() - date.fromisoformat(upload_date)).days
    except (TypeError, ValueError):
        return None  # not read yet / unknown


def _freshness(age: int | None) -> float:
    """A video that went viral THIS month is a stronger signal than one from 2 years ago."""
    if age is None:
        return 1.0
    for days, factor in [(30, 1.3), (90, 1.1), (365, 1.0), (730, 0.8)]:
        if age <= days:
            return factor
    return 0.6


def main():
    cfg = load_config()
    conn = connect(cfg["paths"]["database"])
    apply_settings(conn, cfg)
    extract_missing(conn, cfg)
    mark_repeats(conn, cfg)

    counts = dict(conn.execute("SELECT status, COUNT(*) FROM topics GROUP BY status").fetchall())
    print(f"\nTopics: {counts}")
    print("\n=== ALREADY DONE BY ME (skipped) ===")
    for r in conn.execute("SELECT idea, similar_to, similarity FROM topics WHERE status='done_by_me'"):
        print(f"   {r['similarity']:.2f}  {r['idea']}\n         ~ {r['similar_to']}")
    print("\n=== TOP NEW TOPICS ===")
    for d in ranked_topics(conn, cfg)[:15]:
        print(f"   x{d['outlier']:<5} {d['views']:>8} views  [{d['anime']}] ({d['type']}) {d['idea']}  <- {d['channel']}")


if __name__ == "__main__":
    main()
