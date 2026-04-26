"""
Venus Agent — Context Manager

Builds rich, dynamic context for every LLM call.
Temporal awareness, situational context, conversation history, facts.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta
import locale

from venus.config import settings
from venus.memory.conversation import conversation_memory
from venus.memory.fact_store import fact_store
from venus.memory.identity_log import identity_log
from venus.core.capability_aware import capability_system

logger = logging.getLogger(__name__)

# Italian day/month names
_GIORNI = ["Lunedì", "Martedì", "Mercoledì", "Giovedì", "Venerdì", "Sabato", "Domenica"]
_MESI = ["Gennaio", "Febbraio", "Marzo", "Aprile", "Maggio", "Giugno",
         "Luglio", "Agosto", "Settembre", "Ottobre", "Novembre", "Dicembre"]


class ContextManager:
    """Builds the complete context for each LLM interaction."""

    def get_temporal_context(self) -> str:
        """Current date, time, day of week — in Italian."""
        now = datetime.now()
        utc_now = datetime.now(timezone.utc)

        giorno = _GIORNI[now.weekday()]
        mese = _MESI[now.month - 1]

        return (
            f"[Situazione Attuale]\n"
            f"• Data: {giorno} {now.day} {mese} {now.year}\n"
            f"• Ora locale: {now.strftime('%H:%M')}\n"
            f"• Fuso orario: UTC{now.astimezone().strftime('%z')[:3]}\n"
        )

    async def build_system_prompt(self, user_query: str = "") -> str:
        """Assemble the full system prompt with all context layers."""
        parts: list[str] = []

        # 1. Base personality
        parts.append(settings.agent.system_prompt)

        # 2. Thinking language directive
        if settings.agent.thinking_language == "en":
            parts.append(
                "\n[LANGUAGE DIRECTIVE]\n"
                "• Think and reason internally in English for maximum accuracy.\n"
                "• ALWAYS respond to the user in Italian.\n"
                "• Tool calls and internal processing: English is fine.\n"
                "• Final user-facing message: MUST be in Italian.\n"
            )

        # 3. Temporal awareness
        parts.append(self.get_temporal_context())

        # 4. Capability awareness
        parts.append(capability_system.get_capability_prompt())

        # 5. Identity evolution context
        identity_ctx = await identity_log.build_identity_context()
        if identity_ctx:
            parts.append(identity_ctx)

        # 6. Relevant facts
        if user_query:
            relevant_facts = await fact_store.get_relevant_facts(user_query)
            facts_ctx = await fact_store.format_for_context(relevant_facts)
            if facts_ctx:
                parts.append(facts_ctx)

        return "\n\n".join(parts)

    async def build_messages(
        self,
        user_input: str,
        is_audio: bool = False,
        audio_transcription: str | None = None,
    ) -> list[dict]:
        """Build the full message list for an LLM call."""
        messages: list[dict] = []

        # System prompt
        system_prompt = await self.build_system_prompt(user_input)
        messages.append({"role": "system", "content": system_prompt})

        # Conversation history
        history = await conversation_memory.get_context_messages()
        # Skip system messages from history (we already have our own)
        for msg in history:
            if msg["role"] != "system":
                messages.append(msg)

        # Current user message
        if is_audio and audio_transcription:
            user_content = capability_system.get_audio_context(audio_transcription)
        else:
            user_content = user_input

        messages.append({"role": "user", "content": user_content})

        return messages


context_manager = ContextManager()
