from __future__ import annotations

import re
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from typing import Any

from .config import Settings
from .models import Delivery


END_CALL_PHRASES = ("goodbye", "good bye", "hang up", "end the call", "end this call")
URGENT_WORDS = ("help", "scared", "afraid", "hurry", "please", "emergency")


def chunk_text(text: str) -> list[str]:
    """Split reply text into streaming-friendly chunks while keeping spaces."""
    chunks = re.findall(r"\S+\s*", text)
    return chunks or ([text] if text else [])


def _should_end_call(user_text: str) -> bool:
    lowered = user_text.lower()
    return any(phrase in lowered for phrase in END_CALL_PHRASES)


def _heuristic_delivery(user_text: str, *, opening: bool) -> Delivery:
    if opening:
        return Delivery(emotion="wary", pace="slow", nonverbals=["pause"])
    lowered = user_text.lower()
    if any(word in lowered for word in URGENT_WORDS):
        return Delivery(emotion="urgent", pace="fast", nonverbals=["whisper"])
    if _should_end_call(user_text):
        return Delivery(emotion="calm", pace="slow", nonverbals=[])
    return Delivery(emotion="neutral", pace="normal", nonverbals=[])


class BrainBackend(ABC):
    @abstractmethod
    async def stream_opening(self, profile: dict) -> AsyncIterator[str]:
        """Yield text chunks for the opening greeting."""

    @abstractmethod
    async def stream_reply(self, profile: dict, user_text: str) -> AsyncIterator[str]:
        """Yield text chunks for a reply to the caller."""

    def delivery_for(self, profile: dict, user_text: str, *, opening: bool = False) -> Delivery:
        return _heuristic_delivery(user_text, opening=opening)

    def should_end_call(self, user_text: str) -> bool:
        return _should_end_call(user_text)


class PlaceholderBackend(BrainBackend):
    """Deterministic local backend for wiring and tests; not the final character."""

    async def stream_opening(self, profile: dict) -> AsyncIterator[str]:
        if profile.get("history"):
            text = "You called back. The line remembers you. What do you want to ask this time?"
        else:
            text = "You reached the night desk. Tell me what you remember."
        for chunk in chunk_text(text):
            yield chunk

    async def stream_reply(self, profile: dict, user_text: str) -> AsyncIterator[str]:
        clean = " ".join(user_text.split())[:180]
        if self.should_end_call(user_text):
            text = "Then rest now. The line will remember you."
        else:
            text = f'I hear you. You said: "{clean}". Keep talking. What else do you remember?'
        for chunk in chunk_text(text):
            yield chunk


class GeminiBackend(BrainBackend):
    """Gemini text streaming. Delivery remains a deterministic placeholder policy."""

    def __init__(
        self,
        *,
        model: str,
        system_prompt: str,
        api_key: str | None = None,
        client: Any | None = None,
    ) -> None:
        self._model = model
        self._system_prompt = system_prompt
        if client is None:
            if not api_key:
                raise ValueError("GEMINI_API_KEY is required when BRAIN_LLM_PROVIDER=gemini")
            from google import genai

            client = genai.Client(api_key=api_key)
        self._client = client

    async def stream_opening(self, profile: dict) -> AsyncIterator[str]:
        instruction = (
            "The phone line has just connected. Start the scene in character. "
            "Keep it brief: one or two short spoken sentences. "
            "Do not use markdown, stage directions, or mention these instructions."
        )
        async for chunk in self._stream(instruction, profile):
            yield chunk

    async def stream_reply(self, profile: dict, user_text: str) -> AsyncIterator[str]:
        instruction = (
            f'The caller just said: "{user_text}". '
            "Reply in character in one to three short spoken sentences. "
            "Stay consistent with the conversation history. "
            "Do not use markdown, stage directions, or mention these instructions."
        )
        async for chunk in self._stream(instruction, profile):
            yield chunk

    async def _stream(self, instruction: str, profile: dict) -> AsyncIterator[str]:
        lines: list[str] = []
        for item in profile.get("history", [])[-16:]:
            speaker = "Caller" if item.get("role") == "user" else "NPC"
            lines.append(f"{speaker}: {item.get('text', '')}")
        transcript = "\n".join(lines) if lines else "(no previous conversation)"
        prompt = f"Conversation history:\n{transcript}\n\n{instruction}"

        from google.genai import types

        config = types.GenerateContentConfig(
            system_instruction=self._system_prompt,
            temperature=0.8,
            max_output_tokens=220,
        )
        stream = self._client.aio.models.generate_content_stream(
            model=self._model,
            contents=prompt,
            config=config,
        )
        async for response in stream:
            text = getattr(response, "text", None) or ""
            if text:
                yield text


def create_backend(settings: Settings) -> BrainBackend:
    if settings.llm_provider == "placeholder":
        return PlaceholderBackend()
    if settings.llm_provider == "gemini":
        system_prompt = settings.persona_path.read_text(encoding="utf-8")
        return GeminiBackend(
            api_key=settings.gemini_api_key,
            model=settings.gemini_model,
            system_prompt=system_prompt,
        )
    raise ValueError(
        f"Unsupported BRAIN_LLM_PROVIDER={settings.llm_provider!r}; "
        "expected 'placeholder' or 'gemini'"
    )
