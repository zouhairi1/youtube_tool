"""Anime checklist + competitor list live in the database so the web app can edit them.
config.yaml only seeds them on the first run."""
import json

from core.youtube import normalize_channel

SCHEMA = """
CREATE TABLE IF NOT EXISTS anime (
    name     TEXT PRIMARY KEY,
    enabled  INTEGER DEFAULT 1,
    aliases  TEXT DEFAULT '[]',   -- JSON list
    wiki     TEXT                 -- Fandom wiki base URL
);
CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT                    -- JSON value, overrides config.yaml
);
"""

# Settings the app can change: (config path, label)
EDITABLE = {
    "scripts_per_day": "Scripts per day",
    "shorts_per_channel": "Shorts checked per competitor",
    "dedup_threshold": "Repeat detection (lower = stricter)",
    "ai.claude_model": "Claude model",
    "filters.skip_live_action": "Skip live-action topics",
    "filters.avoid_words": "Avoid topics containing these words",
    "max_topic_age_days": "Skip competitor videos older than (days, 0 = keep all)",
    "telegram.token": "Telegram bot token",
    "telegram.chat_id": "Telegram chat id",
}


def save_setting(conn, key: str, value):
    conn.execute("INSERT OR REPLACE INTO app_settings(key, value) VALUES(?,?)", (key, json.dumps(value)))
    conn.commit()


def seed(conn, cfg: dict):
    conn.executescript(SCHEMA)
    if not conn.execute("SELECT 1 FROM anime").fetchone():
        for a in cfg["anime"]:
            conn.execute(
                "INSERT INTO anime(name, enabled, aliases, wiki) VALUES(?,?,?,?)",
                (a["name"], int(a.get("enabled", True)), json.dumps(a.get("aliases", []), ensure_ascii=False),
                 cfg.get("wikis", {}).get(a["name"])),
            )
    for url in cfg["competitors"]:
        conn.execute("INSERT OR IGNORE INTO channels(url, is_mine) VALUES(?, 0)", (normalize_channel(url),))
    conn.commit()


def apply(conn, cfg: dict) -> dict:
    """Overwrite cfg's anime/competitors/wikis with what the app saved in the database."""
    seed(conn, cfg)
    rows = conn.execute("SELECT * FROM anime ORDER BY name").fetchall()
    cfg["anime"] = [
        {"name": r["name"], "enabled": bool(r["enabled"]), "aliases": json.loads(r["aliases"] or "[]")}
        for r in rows
    ]
    cfg["wikis"] = {r["name"]: r["wiki"] for r in rows if r["wiki"]}
    cfg["competitors"] = [
        r["url"] for r in conn.execute("SELECT url FROM channels WHERE is_mine=0 AND active=1")
    ]
    for key, value in conn.execute("SELECT key, value FROM app_settings"):
        *parents, leaf = key.split(".")
        target = cfg
        for p in parents:
            target = target[p]
        target[leaf] = json.loads(value)
    return cfg
