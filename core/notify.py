"""Telegram message when scripts are ready (free bot, see HOW_TO_USE.md)."""
import requests


def send(cfg: dict, text: str) -> None:
    tg = cfg.get("telegram") or {}
    token, chat = tg.get("token"), tg.get("chat_id")
    if not token or not chat:
        return
    for i in range(0, len(text), 3900):  # Telegram limit: 4096 characters per message
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          json={"chat_id": chat, "text": text[i:i + 3900]}, timeout=20)
        r.raise_for_status()


def scripts_message(scripts: list[dict]) -> str:
    if not scripts:
        return "🎌 Nerd Uncovered: no new script today (no new topics, or all were skipped)."
    parts = [f"🎌 Nerd Uncovered: {len(scripts)} new script(s) ready!"]
    for i, s in enumerate(scripts, 1):
        doubtful = [f for f in s["fact_check"] if f.startswith(("❌", "⚠️"))]
        parts.append(
            f"\n━━━━━━━━ {i}. {s['anime']} ━━━━━━━━\n"
            f"📣 {s['viral_post']}\n\n🎬 {s['title']}\n\n{s['voiceover']}\n\n"
            f"📌 {s['pinned_comment']}\n"
            + (f"\n⚠️ Check: " + " | ".join(doubtful) if doubtful else "")
        )
    return "\n".join(parts)
