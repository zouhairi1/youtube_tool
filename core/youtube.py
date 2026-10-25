"""List a channel's Shorts with views (yt-dlp, no API key)."""
import yt_dlp


def normalize_channel(url: str) -> str:
    url = url.strip().rstrip("/")
    for suffix in ("/shorts", "/videos", "/featured"):
        if url.endswith(suffix):
            url = url[: -len(suffix)]
    return url


def list_shorts(channel_url: str, limit: int) -> tuple[str, list[dict]]:
    """Return (channel name, [{video_id, title, views}]) for the latest Shorts."""
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True, "playlistend": limit}
    with yt_dlp.YoutubeDL(opts) as ydl:  # type: ignore[arg-type]
        info = ydl.extract_info(normalize_channel(channel_url) + "/shorts", download=False)
    if not info:
        raise RuntimeError(f"Could not read channel: {channel_url}")
    name = info.get("channel") or info.get("uploader") or info.get("title") or channel_url
    shorts = [
        {"video_id": e["id"], "title": e.get("title") or "", "views": e.get("view_count") or 0}
        for e in (info.get("entries") or [])
        if e and e.get("id")
    ]
    return name, shorts


def upload_date(video_id: str) -> str | None:
    """'YYYY-MM-DD' of a video (the Shorts tab list doesn't include dates)."""
    opts = {"quiet": True, "no_warnings": True, "skip_download": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:  # type: ignore[arg-type]
            info = ydl.extract_info(f"https://www.youtube.com/shorts/{video_id}", download=False, process=False)
    except Exception:
        return None
    d = (info or {}).get("upload_date")
    return f"{d[:4]}-{d[4:6]}-{d[6:]}" if d else None


def search_shorts(query: str, limit: int = 40) -> list[dict]:
    """YouTube search results that are Shorts (<= 3 min): {channel, channel_url, views, title}."""
    opts = {"extract_flat": True, "quiet": True, "no_warnings": True}
    with yt_dlp.YoutubeDL(opts) as ydl:  # type: ignore[arg-type]
        info = ydl.extract_info(f"ytsearch{limit}:{query}", download=False)
    out = []
    for e in (info or {}).get("entries") or []:
        if e and e.get("channel_url") and (e.get("duration") or 999) <= 180:
            out.append({"channel": e.get("channel") or "", "channel_url": normalize_channel(e["channel_url"]),
                        "views": e.get("view_count") or 0, "title": e.get("title") or ""})
    return out
