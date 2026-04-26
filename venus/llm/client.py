"""
Venus Agent — Ollama Async LLM Client

Singleton wrapper around ollama.AsyncClient with retry logic,
streaming support, and native tool calling integration.
"""

from __future__ import annotations

import asyncio
import logging
from typing import AsyncIterator

from ollama import AsyncClient

from venus.config import settings

logger = logging.getLogger(__name__)


class LLMClient:
    """Async Ollama client — singleton, reusable, with retry logic."""

    _instance: LLMClient | None = None
    _client: AsyncClient | None = None

    def __new__(cls) -> LLMClient:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def _get_client(self) -> AsyncClient:
        if self._client is None:
            self._client = AsyncClient(
                host=settings.llm.base_url,
                timeout=settings.llm.timeout,
            )
        return self._client

    async def chat(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
        model: str | None = None,
        temperature: float | None = None,
        stream: bool = False,
        format_json: bool = False,
    ) -> dict:
        """Send a chat request to Ollama. Returns the full response dict.

        If tools are provided and the model decides to call one,
        the response will contain tool_calls in message.
        """
        client = self._get_client()
        mdl = model or settings.llm.model
        temp = temperature if temperature is not None else settings.llm.temperature

        kwargs: dict = {
            "model": mdl,
            "messages": messages,
            "options": {
                "temperature": temp,
                "num_ctx": settings.llm.context_length,
            },
        }
        if tools:
            kwargs["tools"] = tools
        if format_json:
            kwargs["format"] = "json"

        for attempt in range(3):
            try:
                if stream:
                    return await self._stream_chat(client, kwargs)
                response = await client.chat(**kwargs)
                return response
            except Exception as e:
                wait = 2 ** attempt
                logger.warning(
                    "Ollama request failed (attempt %d/3): %s — retrying in %ds",
                    attempt + 1, e, wait,
                )
                if attempt == 2:
                    raise
                await asyncio.sleep(wait)

        raise RuntimeError("Unreachable")

    async def _stream_chat(self, client: AsyncClient, kwargs: dict) -> dict:
        """Collect streamed chunks into a single response."""
        kwargs["stream"] = True
        full_content = ""
        last_response = {}

        stream = await client.chat(**kwargs)
        async for chunk in stream:
            content = chunk.get("message", {}).get("content", "")
            full_content += content
            last_response = chunk

        # Reconstruct as if it were a non-streamed response
        if last_response:
            last_response["message"]["content"] = full_content
        return last_response

    async def chat_stream(
        self,
        messages: list[dict],
        model: str | None = None,
        temperature: float | None = None,
    ) -> AsyncIterator[str]:
        """Yield text chunks as they stream from the model."""
        client = self._get_client()
        mdl = model or settings.llm.model
        temp = temperature if temperature is not None else settings.llm.temperature

        stream = await client.chat(
            model=mdl,
            messages=messages,
            options={"temperature": temp, "num_ctx": settings.llm.context_length},
            stream=True,
        )
        async for chunk in stream:
            text = chunk.get("message", {}).get("content", "")
            if text:
                yield text

    async def generate_summary(self, text: str) -> str:
        """Generate a concise summary of the given text."""
        response = await self.chat(
            messages=[
                {"role": "system", "content": "Summarize the following content concisely in 2-3 sentences. Keep key facts and details."},
                {"role": "user", "content": text},
            ],
            temperature=0.3,
        )
        return response["message"]["content"]

    async def is_available(self) -> bool:
        """Quick health check on Ollama server."""
        try:
            client = self._get_client()
            await client.list()
            return True
        except Exception:
            return False


llm_client = LLMClient()
