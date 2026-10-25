"""Daily script generation: best topics -> Claude (Gemini backup) -> database + .md export."""
import json
import re
from datetime import date
from pathlib import Path

from core.scripts import to_row, write_script
from find_topics import ranked_topics


def scripts_made_today(conn) -> int:
    return conn.execute(
        "SELECT COUNT(*) FROM scripts WHERE provider != 'manual' "
        "AND date(created_at, 'localtime') = date('now', 'localtime')"
    ).fetchone()[0]


def pick_balanced(topics: list[dict]) -> list[dict]:
    """Best topics first, but rotate between anime so one anime doesn't take every slot."""
    by_anime: dict[str, list[dict]] = {}
    for t in topics:
        by_anime.setdefault(t["anime"], []).append(t)
    picked = []
    while any(by_anime.values()):
        for queue in by_anime.values():
            if queue:
                picked.append(queue.pop(0))
    return picked


def topic_sources(conn, video_id: str) -> list[str]:
    """The topic's transcript + the transcripts of competitor videos on the same idea."""
    ids = [video_id] + [r[0] for r in conn.execute(
        "SELECT video_id FROM topics WHERE status='duplicate' AND similar_to LIKE ?", (f"{video_id}:%",))]
    texts = []
    for vid in ids[:3]:
        row = conn.execute("SELECT text FROM transcripts WHERE video_id=? AND source != 'none'", (vid,)).fetchone()
        if row:
            texts.append(row[0])
    return texts


def write_for_topic(conn, cfg: dict, video_id: str) -> dict:
    """Write one script for a topic, save it, mark the topic as used (or skipped), export it."""
    topic = dict(conn.execute("SELECT * FROM topics WHERE video_id=?", (video_id,)).fetchone())
    s = write_script(cfg, conn, topic, topic_sources(conn, video_id))
    if s["skip"]:
        conn.execute("UPDATE topics SET status='skipped', similar_to=? WHERE video_id=?", (s["skip"], video_id))
        conn.commit()
        return s
    row = to_row(s) | {"video_id": video_id, "anime": topic["anime"]}
    cur = conn.execute(
        f"INSERT INTO scripts({', '.join(row)}) VALUES({', '.join('?' * len(row))})", list(row.values()))
    conn.execute("UPDATE topics SET status='used' WHERE video_id=?", (video_id,))
    conn.commit()
    s["id"] = cur.lastrowid
    s["anime"] = topic["anime"]
    export_script(cfg, s)
    return s


def generate_today(conn, cfg: dict, n: int, log=print) -> list[dict]:
    """Write n scripts; topics the AI skips (can't verify / already covered) are replaced by the next ones."""
    queue = pick_balanced(ranked_topics(conn, cfg))
    if not queue:
        log("No new topics: refresh the channels first.")
    done = []
    for t in queue:
        if len(done) >= n:
            break
        log(f"{len(done) + 1}/{n} [{t['anime']}] {t['idea']}")
        try:
            s = write_for_topic(conn, cfg, t["video_id"])
        except Exception as ex:
            log(f"   !! failed: {ex}")
            continue
        if s["skip"]:
            log(f"   -> {s['skip']} (next topic)")
            continue
        warn = f", {len(s['problems'])} check(s) to look at" if s["problems"] else ""
        log(f"   -> {s['title']}  ({len(s['voiceover'].split())} words, {s['provider']}{warn})")
        done.append(s)
    return done


def export_script(cfg: dict, s: dict) -> Path:
    folder = Path(cfg["paths"]["exports"]) / str(date.today())
    folder.mkdir(parents=True, exist_ok=True)
    slug = re.sub(r"[^\w]+", "_", s["topic_tag"] or s["title"]).strip("_")[:50] or "script"
    path = folder / f"{s['id']:03d}_{slug}.md"
    plan = "\n".join(f"| {r.get('time', '')} | {r.get('visual', '')} | {r.get('overlay', '')} |"
                     for r in s["visual_plan"])
    path.write_text(
        f"# {s['topic_tag']}\n\n**Anime:** {s['anime']} · **Writer:** {s['provider']}\n\n"
        f"## Fact check\n\n" + "\n".join(f"- {line}" for line in s["fact_check"]) +
        f"\n\nSources: {s['sources']}\n\n"
        f"## Viral post\n\n{s['viral_post']}\n\n"
        f"## Title options\n\n" + "\n".join(f"- {t}" for t in s["title_options"]) +
        f"\n\n## Script ({len(s['voiceover'].split())} words)\n\n(25-30 Seconds - Ultra Fast - One Paragraph)\n\n"
        f"{s['voiceover']}\n\n"
        f"## Visual plan\n\n| Time | Visual | Text Overlay |\n|---|---|---|\n{plan}\n\n"
        f"## Pinned comment\n\n{s['pinned_comment']}\n\n## Hashtags\n\n{s['hashtags']}\n"
        + (f"\n## ⚠️ Checks to look at\n\n" + "\n".join(f"- {p}" for p in s["problems"]) if s["problems"] else ""),
        encoding="utf-8",
    )
    return path


def add_manual_script(conn, anime: str, text: str, tag: str) -> None:
    """A script I wrote myself: goes into the memory (never suggested again) and the style examples."""
    conn.execute(
        "INSERT INTO scripts(anime, provider, title, topic_tag, voiceover, hashtags, status, fact_check, "
        "title_options, visual_plan, problems) VALUES(?, 'manual', ?, ?, ?, '', 'used', '[]', '[]', '[]', '[]')",
        (anime, tag, tag, " ".join(text.split())),
    )
    conn.commit()


def loads(raw: str | None) -> list:
    try:
        return json.loads(raw or "[]")
    except json.JSONDecodeError:
        return []
