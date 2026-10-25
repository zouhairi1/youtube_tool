"""Write a NEW script with the master prompt (web fact check), then run quality checks."""
import json
import re
from collections import Counter
from datetime import date

from core import llm
from core.config import ROOT
from core.dedup import embed
from core.llm import generate

MASTER = (ROOT / "prompts" / "master_prompt.md").read_text(encoding="utf-8")
AUTOMATION = (ROOT / "prompts" / "automation.txt").read_text(encoding="utf-8")

BANNED = re.compile(r"\bgod(-tier)?\b|\bkill\w*|\bmurder\w*|\bspoiler|manga readers know", re.I)
FIRST_PERSON = re.compile(r"\bI\b|\bI'm\b|\bI've\b|\b[Mm]e\b|\b[Mm]y\b|\bin my opinion\b")


def covered_topics(conn, limit: int = 80) -> str:
    """My published Shorts (ideas) + every script not rejected (topic tags)."""
    mine = [r[0] for r in conn.execute(
        "SELECT tp.idea FROM topics tp WHERE tp.status='mine' ORDER BY rowid DESC")]
    tags = [r[0] for r in conn.execute(
        "SELECT COALESCE(topic_tag, title) FROM scripts WHERE status != 'rejected' ORDER BY id DESC")]
    items = list(dict.fromkeys([t for t in tags + mine if t]))[:limit]
    return "\n".join(f"  - {t}" for t in items) or "  (none yet)"


def learning_block(conn) -> str:
    """Phase 7: recent approved scripts (my edited versions) + reasons I rejected scripts."""
    parts = []
    good = conn.execute(
        "SELECT voiceover FROM scripts WHERE status IN ('approved','used') AND provider != 'manual' "
        "ORDER BY id DESC LIMIT 3").fetchall()
    if good:
        parts.append("RECENT SCRIPTS THE CREATOR APPROVED (match this energy and level, never reuse the content):")
        parts += [f"- {r[0]}" for r in good]
    reasons = Counter(r[0] for r in conn.execute(
        "SELECT reject_reason FROM scripts WHERE status='rejected' AND reject_reason IS NOT NULL "
        "ORDER BY id DESC LIMIT 30"))
    if reasons:
        parts.append("THE CREATOR REJECTED RECENT SCRIPTS FOR THESE REASONS (avoid them):")
        parts += [f"- {why} (x{n})" for why, n in reasons.most_common()]
    return ("\n".join(parts) + "\n") if parts else ""


def write_script(cfg: dict, conn, topic: dict, sources: list[str], provider: str | None = None) -> dict:
    """topic = row from topics. sources = transcripts on this topic (main one first)."""
    src = "\n\n".join(f"--- SOURCE {i} ---\n{t[:5000]}" for i, t in enumerate(sources, 1))
    base = (AUTOMATION
            .replace("<<DATE>>", str(date.today()))
            .replace("<<COVERED>>", covered_topics(conn))
            .replace("<<LEARNING>>", learning_block(conn))
            .replace("<<N>>", str(len(sources)))
            .replace("<<ANIME>>", topic["anime"] or "unknown")
            .replace("<<IDEA>>", topic["idea"] or "")
            .replace("<<SOURCES>>", src))

    fix = ""
    for attempt in range(2):
        prompt = MASTER + "\n\n" + base.replace("<<FIX>>", fix)
        data = generate(cfg, prompt, role="writer", as_json=True, provider=provider, web=True)
        if data.get("skip"):
            return {"skip": data["skip"], "provider": llm.last_provider}
        s = {
            "topic_tag": data.get("topic_tag", ""),
            "fact_check": data.get("fact_check") or [],
            "sources": data.get("sources", ""),
            "viral_post": data.get("viral_post", ""),
            "title_options": data.get("title_options") or [],
            "voiceover": " ".join((data.get("script") or "").split()),
            "visual_plan": data.get("visual_plan") or [],
            "pinned_comment": data.get("pinned_comment", ""),
            "provider": llm.last_provider,
            "skip": None,
        }
        s["title"] = (s["title_options"] or [s["topic_tag"]])[0]
        s["hashtags"] = hashtags(cfg, topic["anime"], s["topic_tag"])
        s["problems"] = check_script(cfg, s, sources)
        if not s["problems"]:
            break
        fix = ("\nYOUR PREVIOUS ANSWER FAILED THESE CHECKS, fix them and keep the verified facts:\n"
               + "\n".join(f"- {p}" for p in s["problems"]) + "\n")
    return s


def hashtags(cfg: dict, anime: str | None, tag: str) -> str:
    alias = next((a.get("aliases", [""])[0] for a in cfg["anime"] if a["name"] == anime and a.get("aliases")), "")
    words = ["shorts", "anime", (anime or "").replace(" ", "").lower(), alias.replace(" ", "").lower()]
    words += [w.lower() for w in re.findall(r"[A-Za-z]{4,}", tag)[:2]]
    return " ".join(f"#{w}" for w in dict.fromkeys(w for w in words if w))


def check_script(cfg: dict, s: dict, sources: list[str]) -> list[str]:
    text = s["voiceover"]
    problems = []
    words = len(text.split())
    lo, hi = cfg["script"]["min_words"], cfg["script"]["max_words"]
    if not lo <= words <= hi:
        problems.append(f"the script has {words} words, it must be {lo} to {hi}")
    if bad := sorted({m.group(0).lower() for m in BANNED.finditer(text)}):
        problems.append(f"forbidden words used: {', '.join(bad)}")
    if fp := sorted({m.group(0) for m in FIRST_PERSON.finditer(text)}):
        problems.append(f"first person used ({', '.join(fp)}): tell it as a fan post")
    if "?" not in text[-250:]:
        problems.append("end with a verdict + a comment-bait question")
    if len(s["visual_plan"]) < 5:
        problems.append("the visual plan needs 5 rows")
    for src in sources:
        sim, mine, _ = _closest_sentences(cfg, text, src)
        s["copy_similarity"] = max(s.get("copy_similarity", 0), round(sim, 2))
        if sim > cfg["copy_threshold"]:
            problems.append(f'this sentence is too close to the source, rewrite it: "{mine}"')
        if run := _shared_run(text, src, 5):
            problems.append(f'copied 5+ words from the source: "{run}"')
    return problems


def _sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text)
    if len(parts) < 3:  # auto subtitles often have no punctuation: cut every 15 words
        w = text.split()
        parts = [" ".join(w[i:i + 15]) for i in range(0, len(w), 15)]
    return [p for p in parts if len(p.split()) >= 5]


def _closest_sentences(cfg: dict, script: str, source: str) -> tuple[float, str, str]:
    mine, theirs = _sentences(script), _sentences(source)
    if not mine or not theirs:
        return 0.0, "", ""
    sims = embed(cfg, mine) @ embed(cfg, theirs).T
    i, j = divmod(int(sims.argmax()), sims.shape[1])
    return float(sims[i, j]), mine[i], theirs[j]


COMMON = {"the", "a", "an", "of", "to", "in", "and", "is", "it", "that", "this", "on", "for", "with", "was", "his", "he"}


def _shared_run(a: str, b: str, n: int) -> str | None:
    """First run of n+ identical words (ignoring runs made only of common words)."""
    def grams(t):
        w = re.findall(r"\w+", t.lower())
        return {tuple(w[i:i + n]) for i in range(len(w) - n + 1)}
    for g in grams(a) & grams(b):
        if len(set(g) - COMMON) >= 2:
            return " ".join(g)
    return None


def to_row(s: dict) -> dict:
    """Script dict -> scripts table columns."""
    return {
        "title": s["title"], "voiceover": s["voiceover"], "hashtags": s["hashtags"], "angle": s["topic_tag"],
        "provider": s["provider"], "topic_tag": s["topic_tag"], "sources": s["sources"],
        "viral_post": s["viral_post"], "pinned_comment": s["pinned_comment"],
        "fact_check": json.dumps(s["fact_check"], ensure_ascii=False),
        "title_options": json.dumps(s["title_options"], ensure_ascii=False),
        "visual_plan": json.dumps(s["visual_plan"], ensure_ascii=False),
        "problems": json.dumps(s["problems"], ensure_ascii=False),
    }
