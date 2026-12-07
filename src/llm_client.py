"""Unified LLM client for generation and temperature=0 structured JSON judging."""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

import httpx

from src.config import Settings

_JSON_BLOCK_RE = re.compile(r"\{.*\}", re.DOTALL)


@dataclass(frozen=True)
class ChatResult:
    """Text response and latency metadata."""

    text: str
    latency_ms: float
    provider: str
    model: str


def extract_json_object(raw: str) -> dict[str, object]:
    """Parse a JSON object cleanly, stripping optional markdown fences."""
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL).strip()
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = _JSON_BLOCK_RE.search(cleaned)
        if not match:
            raise
        return json.loads(match.group(0))


class LLMClient:
    """Calls Ollama (local, proxy-bypassed), OpenAI, Anthropic, or Gemini."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._local_client = httpx.Client(trust_env=False, timeout=300.0)

    def is_ollama_available(self) -> bool:
        """Check if local Ollama daemon is responding."""
        try:
            resp = self._local_client.get(f"{self.settings.ollama_base_url}/api/tags", timeout=2.0)
            return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def chat(
        self,
        *,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 180,
        json_mode: bool = False,
    ) -> ChatResult:
        """Send a chat completion request to the configured provider."""
        if provider == "ollama":
            return self._call_ollama(model, system_prompt, user_prompt, temperature, max_tokens, json_mode)
        if provider == "openai":
            return self._call_openai(model, system_prompt, user_prompt, temperature, max_tokens, json_mode)
        if provider == "anthropic":
            return self._call_anthropic(model, system_prompt, user_prompt, temperature, max_tokens)
        if provider == "gemini":
            return self._call_gemini(model, system_prompt, user_prompt, temperature, max_tokens, json_mode)
        raise ValueError(f"Unsupported provider: {provider}")

    def _call_ollama(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> ChatResult:
        payload: dict[str, object] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "think": False,
            "options": {"temperature": temperature, "num_predict": max_tokens, "num_ctx": 2048, "num_gpu": 0},
        }
        if json_mode:
            payload["format"] = "json"
        start = time.perf_counter()
        resp = self._local_client.post(f"{self.settings.ollama_base_url}/api/chat", json=payload)
        resp.raise_for_status()
        elapsed = (time.perf_counter() - start) * 1000.0
        text = resp.json().get("message", {}).get("content", "").strip()
        return ChatResult(text=text, latency_ms=elapsed, provider="ollama", model=model)

    def _call_openai(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> ChatResult:
        if not self.settings.openai_api_key:
            raise RuntimeError("OPENAI_API_KEY is not set")
        body: dict[str, object] = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            body["response_format"] = {"type": "json_object"}
        start = time.perf_counter()
        resp = httpx.post(
            "https://api.openai.com/v1/chat/completions",
            headers={"Authorization": f"Bearer {self.settings.openai_api_key}"},
            json=body,
            timeout=60.0,
        )
        resp.raise_for_status()
        elapsed = (time.perf_counter() - start) * 1000.0
        text = resp.json()["choices"][0]["message"]["content"].strip()
        return ChatResult(text=text, latency_ms=elapsed, provider="openai", model=model)

    def _call_anthropic(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
    ) -> ChatResult:
        if not self.settings.anthropic_api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is not set")
        start = time.perf_counter()
        resp = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.settings.anthropic_api_key,
                "anthropic-version": "2023-06-01",
            },
            json={
                "model": model,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        elapsed = (time.perf_counter() - start) * 1000.0
        text = resp.json()["content"][0]["text"].strip()
        return ChatResult(text=text, latency_ms=elapsed, provider="anthropic", model=model)

    def _call_gemini(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float,
        max_tokens: int,
        json_mode: bool,
    ) -> ChatResult:
        if not self.settings.gemini_api_key:
            raise RuntimeError("GEMINI_API_KEY is not set")
        gen_cfg: dict[str, object] = {"temperature": temperature, "maxOutputTokens": max_tokens}
        if json_mode:
            gen_cfg["responseMimeType"] = "application/json"
        start = time.perf_counter()
        resp = httpx.post(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            headers={"x-goog-api-key": self.settings.gemini_api_key},
            json={
                "systemInstruction": {"parts": [{"text": system_prompt}]},
                "contents": [{"parts": [{"text": user_prompt}]}],
                "generationConfig": gen_cfg,
            },
            timeout=60.0,
        )
        resp.raise_for_status()
        elapsed = (time.perf_counter() - start) * 1000.0
        text = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
        return ChatResult(text=text, latency_ms=elapsed, provider="gemini", model=model)
