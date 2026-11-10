"""Phase 1: read my channel + competitor channels into the database.

Usage:  .venv\\Scripts\\python.exe sync.py
"""
import time
from datetime import datetime

from core.anime import detect_anime
from core.config import load_config
from core.db import connect
from core.settings import apply as apply_settings
from core.transcripts import get_transcript
from core.youtube import list_shorts, normalize_channel, upload_date


def sync_channel(conn, cfg, url: str, is_mine: bool, limit: int):
    url = normalize_channel(url)
    name, shorts = list_shorts(url, limit)
    conn.execute(
        "INSERT INTO channels(url, name, is_mine, last_check) VALUES(?,?,?,?) "
        "ON CONFLICT(url) DO UPDATE SET name=excluded.name, last_check=excluded.last_check",
        (url, name, int(is_mine), datetime.now().isoformat(timespec="seconds")),
    )
    new = 0
    for s in shorts:
        known = conn.execute("SELECT 1 FROM transcripts WHERE video_id=?", (s["video_id"],)).fetchone()
        # Detect on title first; for my channel keep every video (anti-repeat memory).
        anime = detect_anime(s["title"], cfg["anime"], only_enabled=False)
        conn.execute(
            "INSERT INTO videos(video_id, channel_url, title, views, anime) VALUES(?,?,?,?,?) "
            "ON CONFLICT(video_id) DO UPDATE SET views=excluded.views",
            (s["video_id"], url, s["title"], s["views"], anime),
        )
        conn.commit()  # free the database before the slow transcript step
        if known or (not is_mine and anime is None and not _maybe_anime(s["title"])):
            continue
        t = get_transcript(s["video_id"], cfg)
        conn.execute(
            "INSERT OR REPLACE INTO transcripts(video_id, language, source, text) VALUES(?,?,?,?)",
            (s["video_id"], t["language"], t["source"], t["text"]),
        )
        conn.execute("UPDATE videos SET upload_date=? WHERE video_id=?", (upload_date(s["video_id"]), s["video_id"]))
        if anime is None:
            anime = detect_anime(s["title"] + " " + t["text"], cfg["anime"], only_enabled=False)
            conn.execute("UPDATE videos SET anime=? WHERE video_id=?", (anime, s["video_id"]))
        conn.commit()
        new += 1
        print(f"   + {s['video_id']} [{anime or '-'}] {t['source']}/{t['language']} | {s['title'][:60]}")
        time.sleep(cfg["request_pause_seconds"])
    conn.commit()
    print(f"== {name}: {len(shorts)} Shorts listed, {new} new transcripts")


def _maybe_anime(title: str) -> bool:
    """Titles without hashtags may still be anime: fetch the transcript to decide."""
    return "#" not in title


def sync_all(conn, cfg):
    print("My channel:")
    sync_channel(conn, cfg, cfg["my_channel"], True, limit=500)
    for url in cfg["competitors"]:
        print(f"Competitor {url}:")
        try:
            sync_channel(conn, cfg, url, False, cfg["shorts_per_channel"])
        except Exception as ex:
            print(f"   !! failed: {ex}")


def main():
    cfg = load_config()
    conn = connect(cfg["paths"]["database"])
    apply_settings(conn, cfg)
    sync_all(conn, cfg)


if __name__ == "__main__":
    main()
