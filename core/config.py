"""Load config.yaml and resolve project paths."""
import glob
import os
import shutil
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent


def load_config() -> dict:
    with open(ROOT / "config.yaml", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for key, rel in cfg["paths"].items():
        cfg["paths"][key] = str(ROOT / rel)
    _load_env_file()
    return cfg


def _load_env_file():
    """Read KEY=value lines from .env (API keys stay out of config.yaml)."""
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip().strip('"'))


def ffmpeg_dir() -> str | None:
    """winget installs FFmpeg outside the PATH of already-open shells."""
    exe = shutil.which("ffmpeg")
    if exe:
        return str(Path(exe).parent)
    pattern = os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\*\bin\ffmpeg.exe")
    found = glob.glob(pattern)
    return str(Path(found[0]).parent) if found else None
