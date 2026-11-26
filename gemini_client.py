"""Gemini API との通信をまとめたモジュール。"""

from __future__ import annotations

from collections.abc import Iterator

from google import genai
from google.genai import types


class GeminiClient:
    def __init__(self, api_key: str, model: str, temperature: float = 0.7):
        self._client = genai.Client(api_key=api_key)
        self.model = model
        self.temperature = temperature

    def _config(self, system_instruction: str | None) -> types.GenerateContentConfig:
        return types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=self.temperature,
        )

    def stream(self, prompt: str, system_instruction: str | None = None) -> Iterator[str]:
        """単発のプロンプトに対する応答をストリーミングで返す。"""
        response = self._client.models.generate_content_stream(
            model=self.model,
            contents=prompt,
            config=self._config(system_instruction),
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text

    def stream_chat(
        self, messages: list[dict], system_instruction: str | None = None
    ) -> Iterator[str]:
        """会話履歴（role: user/assistant, content）を渡して応答をストリーミングで返す。"""
        contents = [
            types.Content(
                role="model" if m["role"] == "assistant" else "user",
                parts=[types.Part(text=m["content"])],
            )
            for m in messages
        ]
        response = self._client.models.generate_content_stream(
            model=self.model,
            contents=contents,
            config=self._config(system_instruction),
        )
        for chunk in response:
            if chunk.text:
                yield chunk.text
