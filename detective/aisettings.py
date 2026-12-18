"""Which AI model "Ask your data" uses: off, a local Ollama model, or an online OpenAI-compatible API.

API keys entered in the app are kept in memory only: never written to disk, logged or sent back to the browser.
"""
from __future__ import annotations

import os
from urllib.parse import urlparse

import httpx
from finengine.llm import Judge

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1", "host.docker.internal", "ollama"}
API_PRESETS = {
    "groq": {"name": "Groq", "url": "https://api.groq.com/openai/v1", "model": "openai/gpt-oss-120b",
             "note": "Free tier, no card needed; daily limits apply.",
             "keys": "https://console.groq.com/keys"},
    "gemini": {"name": "Google Gemini", "url": "https://generativelanguage.googleapis.com/v1beta/openai",
               "note": "Free tier through Google AI Studio; limits apply.", "keys": "https://aistudio.google.com/apikey"},
    "openai": {"name": "OpenAI", "url": "https://api.openai.com/v1", "note": "Paid per use.",
               "keys": "https://platform.openai.com/api-keys"},
    "deepseek": {"name": "DeepSeek", "url": "https://api.deepseek.com/v1", "note": "Low-cost paid API for DeepSeek's open models.",
                 "keys": "https://platform.deepseek.com/api_keys"},
    "openrouter": {"name": "OpenRouter", "url": "https://openrouter.ai/api/v1", "note": "Many models; some free.",
                   "keys": "https://openrouter.ai/keys"},
    "custom": None,
}


def status(provider: str | None, model: str | None, url: str | None) -> dict:
    out = {"provider": provider or "off", "model": model, "url": url, "reachable": False, "models": []}
    if provider != "ollama" or not url:
        return out
    try:
        r = httpx.get(f"{url.rstrip('/')}/api/tags", timeout=3)
        r.raise_for_status()
        out["models"] = [m["name"] for m in r.json().get("models", [])]
        out["reachable"] = True
    except (httpx.HTTPError, ValueError, KeyError):
        pass
    return out


class AISettings:
    """Mutable at runtime from the app, so a user can switch Ollama models without restarting."""

    def __init__(self):
        try:
            self.model = Judge.from_env()
        except RuntimeError:
            self.model = None
        self.url = os.getenv("OLLAMA_URL", "http://localhost:11434")

    def status(self) -> dict:
        m = self.model
        if m and m.provider != "ollama":
            out = {"provider": "api", "model": m.model, "url": m.base_url, "preset": getattr(self, "preset", "custom"),
                   "key": f"set (ends in {m.api_key[-4:]})" if len(m.api_key) >= 8 else "set",
                   "reachable": False, "models": [], "error": ""}
            try:
                out["models"] = m.list_models()
                out["reachable"] = True
            except (RuntimeError, httpx.HTTPError) as e:
                out["error"] = str(e)
            return out
        st = status(m.provider if m else None, m.model if m else None, self.url)
        if not m:                                   # show what is installed locally even while AI is off
            st["models"] = status("ollama", None, self.url)["models"]
        return st

    def set_api(self, preset: str, model: str | None, key: str | None, url: str | None = None,
                allow_http: bool = False) -> dict:
        if preset not in API_PRESETS:
            raise ValueError("Unknown provider.")
        if not key or not key.strip():
            raise ValueError("Paste the API key from your provider's website.")
        base = (API_PRESETS[preset] or {}).get("url") or url or ""
        if not base.startswith("https://") and not allow_http:
            raise ValueError("The API address must start with https://.")
        if not model:
            raise ValueError("Choose a model.")
        self.preset = preset
        self.model = Judge("api", model.strip(), base.rstrip("/"), key.strip())
        return self.status()

    def set(self, provider: str, model: str | None, url: str | None) -> dict:
        if provider == "off":
            self.model = None
            return self.status()
        if provider != "ollama":
            raise ValueError("Use the online API option for providers other than Ollama.")
        url = url or self.url
        host = urlparse(url).hostname or ""
        if host not in LOCAL_HOSTS:
            raise ValueError("The Ollama address must be on this machine (localhost).")
        if not model:
            raise ValueError("Choose a model.")
        self.url = url
        self.model = Judge("ollama", model, url)
        return self.status()
