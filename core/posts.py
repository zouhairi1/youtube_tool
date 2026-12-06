"""Social-post images (X / Reddit style) for the start of a Short: "This fan asked...".
Everything is editable in the app; the PNG is rendered in the browser (html2canvas)."""
import base64
import html
import json
import random
import re
from pathlib import Path

import requests

from core.config import ROOT

POSTS_DIR = ROOT / "data" / "posts"
HEADERS = {"User-Agent": "NerdUncoveredScriptTool/1.0 (personal use)"}
EMOJI = re.compile("[\U0001F000-\U0001FFFF☀-➿️‍]+")


# ---------------------------------------------------------------- defaults
def question_from_post(viral_post: str | None, fallback: str = "", split_colon: bool = True) -> str:
    """'This JJK fan asked a crazy question: who would win?! 🔥' -> 'Who would win?'"""
    text = EMOJI.sub("", viral_post or "").strip()
    if split_colon and ":" in text:
        text = text.split(":", 1)[1].strip()
    text = re.sub(r"\?!+|!\?+", "?", text).strip()
    text = text or fallback
    return text[:1].upper() + text[1:] if text else ""


def random_counts(platform: str) -> dict:
    if platform == "x":
        views = random.randint(4, 25) * 1000 + random.randint(0, 999)
        likes = int(views * random.uniform(0.04, 0.22))
        return {"comments": max(int(likes * random.uniform(0.01, 0.05)), 2),
                "reposts": max(int(likes * random.uniform(0.01, 0.04)), 1), "likes": likes, "views": views}
    up = random.randint(120, 1500)
    return {"upvotes": up, "comments": max(int(up * random.uniform(0.02, 0.07)), 3),
            "shares": max(int(up * random.uniform(0.005, 0.03)), 1)}


def defaults(platform: str, script: dict | None) -> dict:
    s = script or {}
    anime = s.get("anime") or ""
    community = {"Jujutsu Kaisen": "jjkfolk", "One Piece": "OnePiece", "Black Clover": "Blackclover",
                 "Dragon Ball": "dbz"}.get(anime, re.sub(r"\W", "", anime) or "anime")
    return {
        "text": question_from_post(s.get("viral_post"), s.get("topic_tag") or s.get("title") or ""),
        "community": community,
        "time": f"{random.randint(1, 5)}h",
        "layout": "auto",
        "aspect": "16:9" if platform == "x" else "1:1",
        "overlay": "",
        "counts": random_counts(platform),
        "images": [],
    }


# ---------------------------------------------------------------- generate from a script
PLAN_PROMPT = """You prepare a fake fan post image (X or Reddit style) that opens an anime YouTube Short.
Read the script below and return ONLY JSON:
{{
  "anime": "the series, using one of these names if it matches: {anime_names}",
  "question": "the post text: the fan question or claim of the script, as a real fan would post it, max 110 characters, no emojis, no hashtags, no 'This fan asked'",
  "overlay": "{overlay_rule}",
  "images": [{{"search": "official English name of the character, form or item to show (for a wiki search)", "anime": "the series THIS image comes from (crossovers: each side has its own series)"}}]
}}
"images" must have exactly {n} item(s): one per image of the post, all different, in the order they should appear.

SCRIPT:
\"\"\"
{script}
\"\"\"
"""


def plan_from_script(cfg: dict, script: str, n: int, overlay: bool) -> dict:
    """Gemini (free) reads the script: post question, characters to show, optional big text."""
    from core.llm import generate
    names = [a["name"] for a in cfg["anime"]]
    prompt = PLAN_PROMPT.format(
        anime_names=", ".join(names), n=n, script=script[:6000],
        overlay_rule="short CAPS text to print on the image, like 'TOJI VS SAKAMOTO' (max 4 words)" if overlay
        else "empty string")
    plan = generate(cfg, prompt, role="reader", as_json=True, temperature=0.4)
    images = (plan.get("images") or [])[:n]
    while len(images) < n:  # never fewer images than asked
        images.append(images[-1] if images else {"search": plan.get("anime") or "", "anime": plan.get("anime")})
    plan["images"] = images
    return plan


PLACEHOLDER = "placeholder:"


def build_post(platform: str, plan: dict, n: int, aspect: str, uploads: list[bytes], tag: str) -> dict:
    """Full post from the plan: text, big text, random realistic numbers, layout for n images.
    My uploaded images fill the slots in order; empty slots show what image to add."""
    post = defaults(platform, {"anime": plan.get("anime")})
    big = (plan.get("overlay") or "").strip()
    post.update(text=question_from_post(plan.get("question") or "", split_colon=False),
                overlays=[new_overlay(big)] if big else [], aspect=aspect,
                anime=plan.get("anime"), layout={1: "single", 2: "split", 3: "three", 4: "grid"}[n],
                slots=plan["images"], images=[])
    for i, img in enumerate(plan["images"]):
        if i < len(uploads):
            post["images"].append(save_image(uploads[i], f"{tag}_{platform}_{i}_{random.randint(0, 10**8)}.png"))
        else:
            post["images"].append(PLACEHOLDER + (img.get("search") or f"image {i + 1}"))
    return post


def put_image(post: dict, name: str, slot: int | None = None) -> None:
    """A new image takes the given slot, else the first empty slot, else it's added at the end (max 4)."""
    if slot is not None and slot < len(post["images"]):
        post["images"][slot] = name
        return
    for i, cur in enumerate(post["images"]):
        if cur.startswith(PLACEHOLDER):
            post["images"][i] = name
            return
    if len(post["images"]) >= 4:
        post["images"][-1] = name  # full: the new image replaces the last one
    else:
        post["images"].append(name)
    post["layout"] = "auto"  # show the extra image (a fixed 1-image layout would hide it)


def clear_slot(post: dict, i: int) -> None:
    """Remove the image but keep the slot (layout stays the same)."""
    slots = post.get("slots") or []
    label = slots[i].get("search") if i < len(slots) and slots[i].get("search") else f"image {i + 1}"
    post["images"][i] = PLACEHOLDER + label


def remove_image(post: dict, i: int) -> None:
    """Remove the image AND its slot: the post has one image less, the layout adapts."""
    post["images"].pop(i)
    slots = post.get("slots") or []
    if i < len(slots):
        slots.pop(i)
    post["layout"] = "auto"


def move_image(post: dict, i: int, step: int) -> None:
    j = i + step
    if 0 <= j < len(post["images"]):
        imgs = post["images"]
        imgs[i], imgs[j] = imgs[j], imgs[i]
        slots = post.get("slots") or []
        if j < len(slots) and i < len(slots):
            slots[i], slots[j] = slots[j], slots[i]


# ---------------------------------------------------------------- texts on the image
TEXT_POSITIONS = ["center", "top", "bottom", "image 1", "image 2", "image 3", "image 4"]
TEXT_COLORS = {"White": "#FFFFFF", "Yellow": "#FFE14D", "Red": "#FF3B3B", "Cyan": "#4DE1FF"}


def overlays(post: dict) -> list[dict]:
    """Texts printed on the image. Old posts had a single 'overlay' string."""
    if "overlays" not in post:
        old = (post.get("overlay") or "").strip()
        post["overlays"] = [new_overlay(old)] if old else []
    return post["overlays"]


def new_overlay(text: str = "", pos: str = "center") -> dict:
    return {"text": text, "pos": pos, "size": 46, "color": "#FFFFFF"}


def wiki_base(cfg: dict, anime: str | None) -> str | None:
    """Wiki of my checklist anime, else the usual Fandom address (e.g. sakamoto-days.fandom.com)."""
    if not anime:
        return None
    return cfg.get("wikis", {}).get(anime) or f"https://{re.sub(r'[^a-z0-9]+', '-', anime.lower()).strip('-')}.fandom.com"


# ---------------------------------------------------------------- storage
def _post_file(script_id: int | str, platform: str) -> Path:
    return POSTS_DIR / f"{script_id}_{platform}.json"


def load_post(script_id: int | str, platform: str, script: dict | None) -> dict:
    f = _post_file(script_id, platform)
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return defaults(platform, script)


def save_post(script_id: int | str, platform: str, data: dict) -> None:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    _post_file(script_id, platform).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def save_image(data: bytes, name: str) -> str:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    path = POSTS_DIR / name
    path.write_bytes(data)
    return path.name


def image_bytes(name: str) -> bytes | None:
    path = POSTS_DIR / name
    return path.read_bytes() if path.exists() else None


def load_profile(platform: str) -> dict:
    f = POSTS_DIR / f"profile_{platform}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    return {"name": "Nerd Uncovered", "handle": "Nerd.Uncovered", "avatar": None}


def save_profile(platform: str, profile: dict) -> None:
    POSTS_DIR.mkdir(parents=True, exist_ok=True)
    (POSTS_DIR / f"profile_{platform}.json").write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")


# ---------------------------------------------------------------- image sources
ANILIST_QUERY = """query($s:String){Page(perPage:12){characters(search:$s){
  name{full} image{large} media(perPage:3){nodes{title{romaji english}}}}}}"""


def anilist_images(query: str, anime: str | None = None, limit: int = 6) -> list[dict]:
    """Official character pictures from AniList (free API, images can be added in one click).
    Characters from the right anime come first."""
    if not query.strip():
        return []
    r = requests.post("https://graphql.anilist.co", headers=HEADERS, timeout=20,
                      json={"query": ANILIST_QUERY, "variables": {"s": query}})
    chars = (r.json().get("data") or {}).get("Page", {}).get("characters", []) if r.ok else []
    want = {w for w in re.findall(r"\w+", (anime or "").lower()) if len(w) > 2}
    out = []
    for c in chars:
        titles = " ".join(f"{t['title'].get('romaji') or ''} {t['title'].get('english') or ''}"
                          for t in c["media"]["nodes"]).lower()
        out.append({"title": c["name"]["full"], "url": c["image"]["large"],
                    "match": bool(want) and all(w in titles for w in want)})
    out.sort(key=lambda x: not x["match"])
    return out[:limit]


def download(url: str) -> bytes:
    r = requests.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.content


def wiki_images(cfg: dict, anime: str | None, query: str, limit: int = 8) -> list[dict]:
    """Character images from the Fandom wiki, shown in YOUR browser: the image server refuses
    downloads by tools, so you save the one you like and upload it."""
    base = wiki_base(cfg, anime)
    if not base or not query.strip():
        return []
    r = requests.get(f"{base}/api.php", headers=HEADERS, timeout=20, params={
        "action": "query", "generator": "search", "gsrsearch": query, "gsrlimit": limit,
        "prop": "pageimages", "piprop": "original", "format": "json", "formatversion": 2})
    pages = r.json().get("query", {}).get("pages", []) if r.ok else []
    return [{"title": p["title"], "url": p["original"]["source"]} for p in pages if p.get("original")]


# ---------------------------------------------------------------- rendering
def _short(n: int, unit: int, suffix: str, decimals: bool) -> str:
    """X and Reddit round DOWN: 4,567 -> 4.5K (never 4.6K)."""
    if decimals:
        tenths = n * 10 // unit
        return f"{tenths // 10}.{tenths % 10}".removesuffix(".0") + suffix
    return f"{n // unit}{suffix}"


def fmt_x(n: int) -> str:
    if n < 1000:
        return str(n)
    if n < 10_000:
        return _short(n, 1000, "K", True)
    if n < 1_000_000:
        return _short(n, 1000, "K", False)
    return _short(n, 1_000_000, "M", True)


def fmt_reddit(n: int) -> str:
    return str(n) if n < 1000 else _short(n, 1000, "k", True)


def _data_uri(data: bytes) -> str:
    mime = ("image/png" if data[:4] == b"\x89PNG" else
            "image/webp" if data[8:12] == b"WEBP" else "image/jpeg")
    return f"data:{mime};base64,{base64.b64encode(data).decode()}"


ICONS = {
    "comment": '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    "repost": '<path d="m2 9 3-3 3 3"/><path d="M13 18H7a2 2 0 0 1-2-2V6"/><path d="m22 15-3 3-3-3"/>'
              '<path d="M11 6h6a2 2 0 0 1 2 2v10"/>',
    "heart": '<path d="M19 14c1.49-1.46 3-3.21 3-5.5A5.5 5.5 0 0 0 16.5 3c-1.76 0-3 .5-4.5 2-1.5-1.5-2.74-2-4.5-2'
             'A5.5 5.5 0 0 0 2 8.5c0 2.3 1.5 4.05 3 5.5l7 7Z"/>',
    "views": '<path d="M5 20v-7"/><path d="M12 20V5"/><path d="M19 20v-10"/>',
    "bookmark": '<path d="m19 21-7-4-7 4V5a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v16z"/>',
    "share_x": '<path d="M12 3v12"/><path d="m17 8-5-5-5 5"/><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/>',
    "up": '<path d="M12 3.5 20 13h-4.5v7.5h-7V13H4Z"/>',
    "down": '<path d="M12 20.5 4 11h4.5V3.5h7V11H20Z"/>',
    "award": '<circle cx="12" cy="9" r="6"/><path d="M8.5 14 7 22l5-3 5 3-1.5-8"/>',
    "share_r": '<path d="M14 5l7 7-7 7"/><path d="M21 12H10a6 6 0 0 0-6 6v1"/>',
}


def _icon(name: str, size: int, color: str, width: float = 2) -> str:
    return (f'<svg width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" stroke="{color}" '
            f'stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>')


def _avatar(profile: dict, size: int) -> str:
    data = image_bytes(profile["avatar"]) if profile.get("avatar") else None
    if data:
        return (f'<div class="avatar" style="width:{size}px;height:{size}px;'
                f'background-image:url({_data_uri(data)})"></div>')
    letter = html.escape((profile.get("name") or "?")[:1].upper())
    return (f'<div class="avatar" style="width:{size}px;height:{size}px;background:#FF5C7A;display:flex;'
            f'align-items:center;justify-content:center;font-weight:800;font-size:{size // 2}px;color:#fff">'
            f'{letter}</div>')


def _text(o: dict) -> str:
    """One text on the image. Position = where inside its box (the whole image or one image)."""
    where = {"top": "top:6%", "bottom": "bottom:6%"}.get(o["pos"], "top:50%;transform:translateY(-50%)")
    return (f'<div class="overlay" style="{where};font-size:{int(o.get("size", 46))}px;'
            f'color:{o.get("color", "#FFFFFF")}">{html.escape(o["text"])}</div>')


def _cell(item: bytes | str, span: str, texts: str) -> str:
    if isinstance(item, bytes):
        return f'<div class="cell" style="{span}background-image:url({_data_uri(item)})">{texts}</div>'
    return f'<div class="cell ph" style="{span}"><span>🖼️ {html.escape(item)}</span>{texts}</div>'


def _media(images: list[bytes | str], layout: str, aspect: str, texts: list[dict], radius: int) -> str:
    if not images:
        return ""
    if layout == "auto":
        layout = {1: "single", 2: "split", 3: "three", 4: "grid"}[min(len(images), 4)]
    count = {"single": 1, "split": 2, "three": 3, "grid": 4}[layout]
    grid = {"single": "grid-template-columns:1fr", "split": "grid-template-columns:1fr 1fr",
            "grid": "grid-template-columns:1fr 1fr;grid-template-rows:1fr 1fr",
            "three": "grid-template-columns:1.3fr 1fr;grid-template-rows:1fr 1fr"}[layout]
    texts = [t for t in texts if t.get("text", "").strip()]
    cells = []
    for i, item in enumerate(images[:count]):
        mine = "".join(_text({**t, "pos": "center"}) for t in texts if t["pos"] == f"image {i + 1}")
        cells.append(_cell(item, "grid-row:span 2;" if layout == "three" and i == 0 else "", mine))
    whole = "".join(_text(t) for t in texts if not t["pos"].startswith("image"))
    w, h = map(int, aspect.split(":"))
    return (f'<div class="media" style="{grid};aspect-ratio:{w}/{h};border-radius:{radius}px">'
            f'{"".join(cells)}{whole}</div>')


BASE_CSS = """
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&family=Anton&display=swap');
body{margin:0;background:transparent;font-family:Inter,"Segoe UI",Roboto,Arial,sans-serif}
#card{box-sizing:border-box}  /* padding inside the width, so the PNG is exactly the size chosen */
.avatar{border-radius:50%;background-size:cover;background-position:center;flex-shrink:0}
.media{display:grid;gap:5px;overflow:hidden;position:relative;background:#000;width:100%}
.cell{background-size:cover;background-position:center;width:100%;height:100%;position:relative}
.ph{background:linear-gradient(135deg,#252A3B,#141725);display:flex;align-items:flex-start;justify-content:center;
  text-align:center;padding:22% 10px 0;box-sizing:border-box;color:#9AA0B8;font:600 16px Inter,sans-serif}
.overlay{position:absolute;left:3%;right:3%;text-align:center;line-height:1.05;
  font-family:Anton,Impact,sans-serif;font-style:italic;letter-spacing:1px;
  text-shadow:3px 3px 0 #000,-3px -3px 0 #000,3px -3px 0 #000,-3px 3px 0 #000,0 3px 0 #000,0 -3px 0 #000,
  3px 0 0 #000,-3px 0 0 #000,0 6px 14px rgba(0,0,0,.6)}
.dl{margin:16px 0 4px;padding:10px 18px;border:0;border-radius:10px;background:#FF5C7A;color:#fff;
  font:700 15px Inter,sans-serif;cursor:pointer}
"""

X_CSS = """
#card{background:#000;padding:16px 18px 8px;display:flex;gap:12px}
.x-main{flex:1;min-width:0}
.x-head{display:flex;align-items:center;justify-content:space-between;font-size:16px}
.x-name{color:#E7E9EA;font-weight:700}
.x-handle{color:#71767B;font-weight:400}
.x-text{color:#E7E9EA;font-size:16px;line-height:1.35;margin:4px 0 12px;white-space:pre-wrap}
.x-media .media{border:1px solid #2F3336}
.x-actions{display:flex;justify-content:space-between;align-items:center;color:#71767B;font-size:14px;
  margin:12px 0 4px;padding-right:4px}
.x-act{display:flex;align-items:center;gap:8px}
"""

REDDIT_CSS = """
#card{background:#16191D;border-radius:28px;padding:22px 22px 24px}
.r-head{display:flex;gap:14px;align-items:center}
.r-l1{color:#B7C0C7;font-weight:700;font-size:17px}
.r-time{color:#8A969F;font-weight:400}
.r-l2{color:#8A969F;font-size:16px;margin-top:2px}
.r-title{color:#F2F4F5;font-size:28px;font-weight:700;line-height:1.28;margin:16px 0 18px;white-space:pre-wrap}
.r-actions{display:flex;justify-content:space-between;margin-top:22px}
.r-group{display:flex;gap:12px}
.pill{display:flex;align-items:center;gap:10px;height:52px;padding:0 20px;border-radius:999px;
  border:1.5px solid #2C343A;background:#1B2024;color:#E3E7EA;font-size:18px;font-weight:600}
.sep{width:1.5px;height:24px;background:#3A444B}
"""


def post_images(post: dict) -> list[bytes | str]:
    """Saved images as bytes; empty slots as their label (what to show)."""
    out = []
    for name in post["images"]:
        if name.startswith(PLACEHOLDER):
            out.append(name[len(PLACEHOLDER):])
        elif (data := image_bytes(name)) is not None:
            out.append(data)
    return out


def render_html(platform: str, profile: dict, post: dict, images: list[bytes | str], width: int, scale: float,
                filename: str) -> str:
    c = post["counts"]
    text = html.escape(post["text"])
    if platform == "x":
        icon = lambda n: _icon(n, 19, "#71767B", 1.8)  # noqa: E731
        body = f"""
<div id="card" style="width:{width}px">
  {_avatar(profile, 44)}
  <div class="x-main">
    <div class="x-head"><div><span class="x-name">{html.escape(profile['name'])}</span>
      <span class="x-handle">@{html.escape(profile['handle'])} · {html.escape(post['time'])}</span></div>
      <span style="color:#71767B;font-size:20px;letter-spacing:1px">···</span></div>
    <div class="x-text">{text}</div>
    <div class="x-media">{_media(images, post['layout'], post['aspect'], overlays(post), 16)}</div>
    <div class="x-actions">
      <div class="x-act">{icon('comment')}{fmt_x(c['comments'])}</div>
      <div class="x-act">{icon('repost')}{fmt_x(c['reposts'])}</div>
      <div class="x-act">{icon('heart')}{fmt_x(c['likes'])}</div>
      <div class="x-act">{icon('views')}{fmt_x(c['views'])}</div>
      <div class="x-act" style="gap:18px">{icon('bookmark')}{icon('share_x')}</div>
    </div>
  </div>
</div>"""
        css = X_CSS
    else:
        icon = lambda n: _icon(n, 24, "#E3E7EA", 1.9)  # noqa: E731
        body = f"""
<div id="card" style="width:{width}px">
  <div class="r-head">{_avatar(profile, 50)}
    <div><div class="r-l1">{html.escape(post['community'])} <span class="r-time">{html.escape(post['time'])}</span></div>
    <div class="r-l2">{html.escape(profile['handle'])}</div></div></div>
  <div class="r-title">{text}</div>
  {_media(images, post['layout'], post['aspect'], overlays(post), 22)}
  <div class="r-actions">
    <div class="r-group">
      <div class="pill">{icon('up')}{fmt_reddit(c['upvotes'])}<div class="sep"></div>{icon('down')}</div>
      <div class="pill">{icon('comment')}{fmt_reddit(c['comments'])}</div>
    </div>
    <div class="r-group">
      <div class="pill" style="padding:0 16px">{icon('award')}</div>
      <div class="pill">{icon('share_r')}{fmt_reddit(c['shares'])}</div>
    </div>
  </div>
</div>"""
        css = REDDIT_CSS
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>{BASE_CSS}{css}</style>
<script src="https://cdnjs.cloudflare.com/ajax/libs/html2canvas/1.4.1/html2canvas.min.js"></script></head>
<body>{body}
<button class="dl" onclick="exportPng()">⬇ Download PNG</button>
<script>
function exportPng(){{
  document.fonts.ready.then(function(){{
    html2canvas(document.getElementById('card'),{{scale:{scale},backgroundColor:null}}).then(function(cv){{
      var a=document.createElement('a'); a.download={json.dumps(filename)}; a.href=cv.toDataURL('image/png'); a.click();
    }});
  }});
}}
</script></body></html>"""
