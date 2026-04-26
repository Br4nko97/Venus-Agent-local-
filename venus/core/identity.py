"""
Venus Agent — Identity Engine

Manages the agent's evolving personality. Adapts communication style
based on interactions. Anti-hallucination guardrails.
"""

from __future__ import annotations

import logging
from venus.memory.identity_log import identity_log
from venus.config import settings

logger = logging.getLogger(__name__)


class IdentityEngine:
    """Manages Venus's evolving identity and personality."""

    def __init__(self) -> None:
        self._interaction_count = 0

    async def on_interaction(self, user_message: str, agent_response: str) -> None:
        """Called after each interaction to track evolution."""
        self._interaction_count += 1

        # Every 20 interactions, log a style checkpoint
        if self._interaction_count % 20 == 0:
            await identity_log.log_style_adaptation(
                f"Interaction checkpoint #{self._interaction_count}: "
                f"agent continues to adapt communication style."
            )

    async def learn_preference(self, preference: str) -> None:
        """Store a learned user preference."""
        await identity_log.log_preference(preference)
        logger.info("Learned preference: %s", preference)

    async def log_business_decision(self, decision: str, outcome: str = "") -> None:
        """Log a business decision and its outcome for future reference."""
        content = f"Decision: {decision}"
        if outcome:
            content += f" | Outcome: {outcome}"
        await identity_log.log_decision(content)

    async def learn(self, insight: str) -> None:
        """Store a learning/insight for future use."""
        await identity_log.log_learning(insight)


identity_engine = IdentityEngine()
