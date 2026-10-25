"""Get a Short's transcript: YouTube subtitles first, Whisper as fallback."""
import os
import time
from pathlib import Path

import yt_dlp
from youtube_transcript_api import IpBlocked, RequestBlocked, YouTubeTranscriptApi

from core.config import ffmpeg_dir

_api = YouTubeTranscriptApi()
_whisper = None


def get_transcript(video_id: str, cfg: dict) -> dict:
    """Return {language, source, text}. source = subtitles / whisper / none."""
    # When YouTube blocks us for asking too fast, wait and retry before using slow Whisper.
    for wait in [0, *cfg.get("blocked_retry_seconds", [30, 90])]:
        time.sleep(wait)
        try:
            return _from_subtitles(video_id)
        except (RequestBlocked, IpBlocked):
            continue
        except Exception:
            break  # no subtitles for this video: Whisper is the only way
    try:
        return _from_whisper(video_id, cfg)
    except Exception as ex:
        return {"language": None, "source": "none", "text": f"[error: {type(ex).__name__}]"}


def _from_subtitles(video_id: str) -> dict:
    tracks = list(_api.list(video_id))
    # The first track is the original language; the others are YouTube auto-dubs.
    track = tracks[0]
    text = " ".join(s.text for s in track.fetch()).replace("\n", " ")
    return {"language": track.language_code, "source": "subtitles", "text": text}


def _from_whisper(video_id: str, cfg: dict) -> dict:
    global _whisper
    tmp = Path(cfg["paths"]["audio_tmp"])
    tmp.mkdir(parents=True, exist_ok=True)
    opts = {
        "format": "bestaudio/best",
        "outtmpl": str(tmp / f"{video_id}.%(ext)s"),
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "ffmpeg_location": ffmpeg_dir(),
    }
    with yt_dlp.YoutubeDL(opts) as ydl:  # type: ignore[arg-type]
        info = ydl.extract_info(f"https://www.youtube.com/shorts/{video_id}", download=True)
        audio = ydl.prepare_filename(info)
    try:
        if _whisper is None:
            from faster_whisper import WhisperModel
            _whisper = WhisperModel(cfg["whisper_model"], device="cpu", compute_type="int8")
        # beam_size=1 + skipping silence: about 2x faster, enough to understand the idea
        segments, info = _whisper.transcribe(audio, beam_size=1, vad_filter=True)
        text = " ".join(s.text.strip() for s in segments)
        return {"language": info.language, "source": "whisper", "text": text}
    finally:
        if os.path.exists(audio):
            os.remove(audio)
