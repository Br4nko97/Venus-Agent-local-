"""
Venus Agent — Conversation Memory

Stores messages, provides context window, and performs progressive summarization.
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timezone

from venus.memory.database import db
from venus.config import settings

logger = logging.getLogger(__name__)


class ConversationMemory:
    """Manages conversation history with progressive summarization."""

    def __init__(self) -> None:
        self._current_conv_id: int | None = None

    async def ensure_conversation(self) -> int:
        """Get or create the active conversation."""
        if self._current_conv_id is not None:
            return self._current_conv_id

        row = await db.fetch_one(
            "SELECT id FROM conversations WHERE active = 1 ORDER BY id DESC LIMIT 1"
        )
        if row:
            self._current_conv_id = row["id"]
        else:
            self._current_conv_id = await db.insert("conversations", {
                "started_at": datetime.now(timezone.utc).isoformat(),
                "active": 1,
            })
            logger.info("New conversation started: #%d", self._current_conv_id)

        return self._current_conv_id

    async def add_message(
        self,
        role: str,
        content: str,
        msg_type: str = "text",
        tool_calls: list | None = None,
        tool_results: list | None = None,
    ) -> int:
        conv_id = await self.ensure_conversation()
        msg_id = await db.insert("messages", {
            "conversation_id": conv_id,
            "role": role,
            "content": content,
            "msg_type": msg_type,
            "tool_calls": json.dumps(tool_calls) if tool_calls else None,
            "tool_results": json.dumps(tool_results) if tool_results else None,
        })
        return msg_id

    async def get_recent_messages(self, limit: int | None = None) -> list[dict]:
        """Get recent messages for context, respecting MAX_CONVERSATION_HISTORY."""
        conv_id = await self.ensure_conversation()
        n = limit or settings.memory.max_conversation_history

        rows = await db.fetch_all(
            """SELECT role, content, msg_type, tool_calls, tool_results, created_at
               FROM messages
               WHERE conversation_id = ?
               ORDER BY id DESC
               LIMIT ?""",
            (conv_id, n),
        )
        # Return in chronological order
        rows.reverse()
        return rows

    async def get_context_messages(self) -> list[dict]:
        """Build the messages list for LLM context.

        Returns conversation summary (if available) + recent messages
        formatted as {role, content} dicts ready for Ollama.
        """
        conv_id = await self.ensure_conversation()
        messages: list[dict] = []

        # Add conversation summary if present
        conv = await db.fetch_one(
            "SELECT summary FROM conversations WHERE id = ?", (conv_id,)
        )
        if conv and conv["summary"]:
            messages.append({
                "role": "system",
                "content": f"[Conversation summary so far]\n{conv['summary']}",
            })

        # Add recent messages
        recent = await self.get_recent_messages()
        for msg in recent:
            messages.append({"role": msg["role"], "content": msg["content"]})

        return messages

    async def get_message_count(self) -> int:
        conv_id = await self.ensure_conversation()
        row = await db.fetch_one(
            "SELECT COUNT(*) as cnt FROM messages WHERE conversation_id = ?",
            (conv_id,),
        )
        return row["cnt"] if row else 0

    async def save_summary(self, summary: str) -> None:
        """Store a progressive summary of older messages."""
        conv_id = await self.ensure_conversation()
        await db.execute(
            "UPDATE conversations SET summary = ? WHERE id = ?",
            (summary, conv_id),
        )
        logger.info("Conversation #%d summary updated", conv_id)

    async def reset(self) -> None:
        """Close current conversation and start a fresh one."""
        if self._current_conv_id:
            await db.execute(
                "UPDATE conversations SET active = 0 WHERE id = ?",
                (self._current_conv_id,),
            )
        self._current_conv_id = None
        await self.ensure_conversation()
        logger.info("Conversation reset — new conversation started")

    async def should_summarize(self) -> bool:
        """Check if we've passed the threshold for summarization."""
        count = await self.get_message_count()
        return count >= settings.memory.summary_threshold


conversation_memory = ConversationMemory()
