"""Turn a transcript (any language) into an English topic: anime + idea + type."""
import json

from core.config import ROOT
from core.llm import generate

PROMPT = (ROOT / "prompts" / "topic_extract.txt").read_text(encoding="utf-8")


def extract_topic(cfg: dict, title: str, transcript: str, anime_hint: str | None) -> dict:
    names = [a["name"] for a in cfg["anime"]]
    prompt = PROMPT.format(
        anime_list=", ".join(names),
        anime_hint=anime_hint or "unknown",
        title=title,
        transcript=transcript[:4000],
    )
    data = generate(cfg, prompt, role="reader", as_json=True, temperature=0.2)
    anime = data.get("anime")
    if anime not in names:  # keep only checklist names (AI may answer "JJK", "null"...)
        anime = anime_hint if anime else None
    return {
        "anime": anime,
        "idea": (data.get("idea") or "").strip(),
        "characters": json.dumps(data.get("characters") or [], ensure_ascii=False),
        "type": data.get("type") or "other",
        "angle": data.get("angle") or "",
    }
