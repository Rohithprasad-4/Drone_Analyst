"""Optional LLM layer (Gemini). The agent works without it; with a key it phrases answers and the
one-sentence summary from facts the rule-based pipeline already extracted.

NOT exercised against the live API in my development environment (no network to Google there):
the tests use a fake client. Check it with your own key before relying on it.
"""
from __future__ import annotations

import os
from typing import Protocol

DEFAULT_MODEL = "gemini-3.6-flash"


class LLM(Protocol):
    def complete(self, system: str, prompt: str) -> str: ...


class GeminiClient:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL) -> None:
        from google import genai   # imported lazily so the app runs without the package/key

        self.model = model
        self._client = genai.Client(api_key=api_key)

    def complete(self, system: str, prompt: str) -> str:
        from google.genai import types

        response = self._client.models.generate_content(
            model=self.model, contents=prompt,
            config=types.GenerateContentConfig(system_instruction=system, temperature=0.2,
                                               max_output_tokens=500))
        return (response.text or "").strip()


def get_llm(api_key: str | None = None, model: str | None = None) -> LLM | None:
    key = api_key or os.environ.get("GEMINI_API_KEY")
    if not key:
        return None
    try:
        return GeminiClient(key, model or os.environ.get("GEMINI_MODEL", DEFAULT_MODEL))
    except Exception:   # package missing or bad config: fall back to the rule-based agent
        return None
