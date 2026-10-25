"""One generate() for both AI providers: Claude (Pro plan via CLI) and Gemini (free API)."""
import json
import os
import re
import shutil
import time

_gemini_client = None
_gemini_key_index = 0
last_provider = None  # which provider answered the last call (after fallback)


def generate(cfg: dict, prompt: str, role: str = "writer", as_json: bool = False,
             provider: str | None = None, temperature: float = 0.8, web: bool = False) -> str | dict:
    """role = reader (topics) or writer (scripts). provider overrides config.
    web=True lets the AI search the web (fact checking).
    If the provider fails, the role's fallback (e.g. writer_fallback) is tried."""
    global last_provider
    ai = cfg["ai"]
    provider = provider or ai[f"{role}_provider"]
    fallback = ai.get(f"{role}_fallback")
    try:
        result = _call(ai, provider, role, prompt, as_json, temperature, web)
    except Exception:
        if not fallback or fallback == provider:
            raise
        provider = fallback
        result = _call(ai, provider, role, prompt, as_json, temperature, web)
    last_provider = provider
    return result


def _call(ai: dict, provider: str, role: str, prompt: str, as_json: bool, temperature: float, web: bool):
    if provider == "gemini":
        model = ai.get(f"gemini_{role}_model") or ai["gemini_model"]
        text = _gemini(ai, model, prompt, as_json, temperature, web)
    elif provider == "claude_code":
        text = _claude_code(ai, prompt, web)
    else:
        raise ValueError(f"Unknown AI provider: {provider}")
    return _parse_json(text) if as_json else text.strip()


def _gemini_keys(ai: dict) -> list[str]:
    """GEMINI_API_KEY, then backups GEMINI_API_KEY_2, _3... from .env."""
    name = ai["gemini_api_key_env"]
    keys = [os.environ.get(name)] + [os.environ.get(f"{name}_{i}") for i in range(2, 10)]
    return [k for k in keys if k]


def _gemini(ai: dict, model: str, prompt: str, as_json: bool, temperature: float, web: bool = False) -> str:
    global _gemini_client, _gemini_key_index
    from google import genai
    from google.genai import types

    keys = _gemini_keys(ai)
    if web:
        # Google Search grounding can't be combined with JSON mode: JSON is parsed from the text.
        config = types.GenerateContentConfig(
            temperature=temperature, tools=[types.Tool(google_search=types.GoogleSearch())])
    else:
        config = types.GenerateContentConfig(
            temperature=temperature,
            response_mime_type="application/json" if as_json else "text/plain",
        )
    for attempt in range(4 + len(keys)):
        if _gemini_client is None:
            _gemini_client = genai.Client(api_key=keys[_gemini_key_index % len(keys)])
        try:
            r = _gemini_client.models.generate_content(model=model, contents=prompt, config=config)
            return r.text or ""
        except Exception as ex:
            if "429" in str(ex) or "RESOURCE_EXHAUSTED" in str(ex):
                # Limit reached on this key: switch to the next key, wait only after trying all keys.
                _gemini_key_index += 1
                _gemini_client = None
                if _gemini_key_index % len(keys) == 0:
                    time.sleep(20 * (attempt + 1))
                continue
            if "503" in str(ex):
                time.sleep(20 * (attempt + 1))
                continue
            raise
    raise RuntimeError("Gemini rate limit on all keys: try again later")


def _claude_code(ai: dict, prompt: str, web: bool = False) -> str:
    """Claude through the Claude Code CLI = uses your Pro plan, no API key.
    Only the web tools are ever available: Claude can search, never touch files or run commands."""
    import subprocess
    import tempfile

    exe = shutil.which("claude") or os.path.expanduser(r"~\.local\bin\claude.exe")
    cmd = [exe, "-p", "--output-format", "text"]
    if web:
        cmd += ["--tools", "WebSearch,WebFetch", "--allowedTools", "WebSearch,WebFetch"]
    else:
        cmd += ["--tools", ""]
    if ai.get("claude_model"):
        cmd += ["--model", ai["claude_model"]]
    env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDECODE")}
    r = subprocess.run(
        cmd, input=prompt, capture_output=True, text=True, encoding="utf-8",
        env=env, cwd=tempfile.gettempdir(), timeout=600,
    )
    if r.returncode != 0:
        raise RuntimeError(f"claude CLI failed: {(r.stderr or r.stdout)[:300]}")
    return r.stdout


def _parse_json(text: str) -> dict:
    text = text.strip()
    if text.startswith("SKIP"):
        return {"skip": text.splitlines()[0]}
    m = re.search(r"\{.*\}", text, re.S)
    return json.loads(m.group(0) if m else text)
