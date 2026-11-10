"""SQLite database: channels, videos, transcripts, topics, scripts."""
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS channels (
    url        TEXT PRIMARY KEY,
    name       TEXT,
    is_mine    INTEGER DEFAULT 0,
    active     INTEGER DEFAULT 1,
    last_check TEXT
);
CREATE TABLE IF NOT EXISTS videos (
    video_id    TEXT PRIMARY KEY,
    channel_url TEXT REFERENCES channels(url),
    title       TEXT,
    views       INTEGER,
    anime       TEXT,            -- detected from the checklist, NULL = not one of my anime
    added_at    TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE IF NOT EXISTS channel_suggestions (
    url          TEXT PRIMARY KEY,
    name         TEXT,
    anime        TEXT,
    videos       INTEGER,          -- how many of its Shorts appeared in the search
    median_views INTEGER,
    example      TEXT,             -- one of its video titles
    status       TEXT DEFAULT 'new' -- new / added / ignored
);
CREATE TABLE IF NOT EXISTS transcripts (
    video_id TEXT PRIMARY KEY REFERENCES videos(video_id),
    language TEXT,
    source   TEXT,               -- subtitles / whisper / none
    text     TEXT
);
CREATE TABLE IF NOT EXISTS topics (
    video_id   TEXT PRIMARY KEY REFERENCES videos(video_id),
    anime      TEXT,
    idea       TEXT,              -- one English sentence, no wording from the source
    characters TEXT,              -- JSON list
    type       TEXT,              -- theory / character / list / ...
    angle      TEXT,              -- the angle the source video used (we must pick another)
    embedding  BLOB,
    similar_to TEXT,              -- closest topic I already did / another source
    similarity REAL,
    status     TEXT DEFAULT 'new' -- new / done_by_me / duplicate / used / skipped
);
CREATE TABLE IF NOT EXISTS scripts (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
    video_id   TEXT REFERENCES videos(video_id),
    anime      TEXT,
    angle      TEXT,
    provider   TEXT,
    title      TEXT,
    voiceover  TEXT,
    hashtags   TEXT,
    status     TEXT DEFAULT 'new' -- new / approved / used / rejected
);
"""


# Columns added after the first version: created automatically on old databases.
NEW_COLUMNS = {
    "channels": {
        "tier": "TEXT DEFAULT 'normal'",  # best / good / normal (my ranking)
    },
    "channel_suggestions": {
        "similarity": "REAL",           # how much its titles look like my best/good channels
    },
    "videos": {
        "upload_date": "TEXT",         # YYYY-MM-DD, recent videos rank higher
    },
    "scripts": {
        "topic_tag": "TEXT",
        "fact_check": "TEXT",          # JSON list of ✅ ❌ ⚠️ 🆕 lines
        "sources": "TEXT",
        "viral_post": "TEXT",
        "title_options": "TEXT",       # JSON list
        "visual_plan": "TEXT",         # JSON list of {time, visual, overlay}
        "pinned_comment": "TEXT",
        "problems": "TEXT",            # JSON list: checks that still failed
        "reject_reason": "TEXT",
        "published_video_id": "TEXT",  # my Short made from this script (linked automatically)
    },
}


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    # timeout: wait for a running refresh instead of failing with "database is locked"
    conn = sqlite3.connect(path, timeout=60)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")  # pages can read while a refresh writes
    except sqlite3.OperationalError:
        pass
    conn.executescript(SCHEMA)
    for table, cols in NEW_COLUMNS.items():
        have = {r["name"] for r in conn.execute(f"PRAGMA table_info({table})")}
        for col, kind in cols.items():
            if col not in have:
                conn.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")
    conn.commit()
    return conn
