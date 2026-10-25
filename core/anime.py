"""Detect which checklist anime a video is about (aliases + hashtags, any language)."""
import re


def _norm(s: str) -> str:
    return re.sub(r"[^\w]+", " ", s.lower()).strip()


def detect_anime(text: str, anime_list: list[dict], only_enabled: bool = True) -> str | None:
    """Return the anime whose name/aliases appear most often in text, or None."""
    hay = f" {_norm(text)} "
    squashed = hay.replace(" ", "")  # catches hashtags like #onepiece, #jujutsukaisen
    best, best_hits = None, 0
    for a in anime_list:
        if only_enabled and not a.get("enabled", True):
            continue
        hits = 0
        for term in [a["name"], *a.get("aliases", [])]:
            t = _norm(term)
            if not t:
                continue
            hits += hay.count(f" {t} ")
            if len(t.replace(" ", "")) >= 6:
                hits += squashed.count(t.replace(" ", ""))
        if hits > best_hits:
            best, best_hits = a["name"], hits
    return best
