"""
Venus Agent — Identity Evolution Log

Tracks how the agent evolves over time: learned preferences,
communication style adaptations, and significant decisions.
"""

from __future__ import annotations

import logging
from venus.memory.database import db

logger = logging.getLogger(__name__)


class IdentityLog:
    """Tracks the agent's evolving identity and user preferences."""

    async def log_event(self, event_type: str, content: str) -> int:
        event_id = await db.insert("identity_events", {
            "event_type": event_type,
            "content": content,
        })
        logger.debug("Identity event [%s]: %s", event_type, content[:100])
        return event_id

    async def log_preference(self, preference: str) -> int:
        return await self.log_event("user_preference", preference)

    async def log_style_adaptation(self, adaptation: str) -> int:
        return await self.log_event("style_adaptation", adaptation)

    async def log_decision(self, decision: str) -> int:
        return await self.log_event("business_decision", decision)

    async def log_learning(self, learning: str) -> int:
        return await self.log_event("learning", learning)

    async def get_recent_events(self, limit: int = 20) -> list[dict]:
        return await db.fetch_all(
            "SELECT * FROM identity_events ORDER BY id DESC LIMIT ?",
            (limit,),
        )

    async def get_events_by_type(self, event_type: str, limit: int = 10) -> list[dict]:
        return await db.fetch_all(
            "SELECT * FROM identity_events WHERE event_type = ? ORDER BY id DESC LIMIT ?",
            (event_type, limit),
        )

    async def build_identity_context(self) -> str:
        """Build identity context string for the LLM system prompt."""
        preferences = await self.get_events_by_type("user_preference", 10)
        learnings = await self.get_events_by_type("learning", 5)

        lines: list[str] = []
        if preferences:
            lines.append("[User Preferences Learned]")
            for p in preferences:
                lines.append(f"- {p['content']}")

        if learnings:
            lines.append("[Key Learnings]")
            for l in learnings:
                lines.append(f"- {l['content']}")

        return "\n".join(lines)


identity_log = IdentityLog()
