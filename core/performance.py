"""Phase 7 D: learn from MY channel's views.
- link each approved script to the Short I published from it (same text = same video)
- views per anime / topic type on my channel -> boost the topic ranking"""
import statistics

from core.dedup import embed

MIN_SAMPLES = 3       # a type needs at least this many of my Shorts before it changes the ranking
LINK_SIMILARITY = 0.80


def link_published(conn, cfg) -> int:
    """Match my Shorts' transcripts with scripts I approved; mark those scripts as used."""
    scripts = conn.execute(
        "SELECT id, voiceover FROM scripts WHERE status IN ('approved','used') AND published_video_id IS NULL"
    ).fetchall()
    videos = conn.execute(
        """SELECT v.video_id, t.text FROM videos v JOIN channels c ON c.url = v.channel_url
           JOIN transcripts t ON t.video_id = v.video_id
           WHERE c.is_mine = 1 AND t.source != 'none'
             AND v.video_id NOT IN (SELECT published_video_id FROM scripts WHERE published_video_id IS NOT NULL)"""
    ).fetchall()
    if not scripts or not videos:
        return 0
    sims = embed(cfg, [s["voiceover"] for s in scripts]) @ embed(cfg, [v["text"][:2000] for v in videos]).T
    linked = 0
    for i, s in enumerate(scripts):
        j = int(sims[i].argmax())
        if sims[i, j] >= LINK_SIMILARITY:
            conn.execute("UPDATE scripts SET published_video_id=?, status='used' WHERE id=?",
                         (videos[j]["video_id"], s["id"]))
            sims[:, j] = -1  # one video = one script
            linked += 1
    conn.commit()
    if linked:
        print(f"Linked {linked} published Short(s) to their scripts")
    return linked


def my_videos(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT v.video_id, v.title, v.views, tp.anime, tp.type, tp.idea, s.id AS script_id, s.viral_post
           FROM videos v JOIN channels c ON c.url = v.channel_url
           LEFT JOIN topics tp ON tp.video_id = v.video_id
           LEFT JOIN scripts s ON s.published_video_id = v.video_id
           WHERE c.is_mine = 1"""
    ).fetchall()
    return [dict(r) for r in rows]


def hook_form(post: str | None) -> str:
    p = (post or "").lower()
    for key, name in [("asked", "fan asked"), ("theory", "fan theory"), ("noticed", "fan noticed"),
                      ("losing it", "fans losing it"), ("need to be stopped", "fans need to be stopped"),
                      ("are wrong", "fans are wrong")]:
        if key in p:
            return name
    return "other"


def type_factors(conn) -> dict[str, float]:
    """Views of my Shorts per topic type, relative to my median. Used to boost the ranking."""
    vids = [v for v in my_videos(conn) if v["type"] and v["views"]]
    if len(vids) < MIN_SAMPLES:
        return {}
    median = max(statistics.median(v["views"] for v in vids), 1)
    by_type: dict[str, list[int]] = {}
    for v in vids:
        by_type.setdefault(v["type"], []).append(v["views"])
    return {
        t: min(max(statistics.median(views) / median, 0.5), 2.0)
        for t, views in by_type.items() if len(views) >= MIN_SAMPLES
    }
