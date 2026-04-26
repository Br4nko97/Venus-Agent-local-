"""
Venus Agent — Fact Store

Anti-hallucination system: stores facts with confidence levels,
tracks staleness, and prevents propagation of unverified information.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

from venus.memory.database import db
from venus.config import settings

logger = logging.getLogger(__name__)


class FactStore:
    """Manages verified/unverified facts with staleness tracking."""

    async def add_fact(
        self,
        topic: str,
        content: str,
        confidence: str = "unverified",
        source: str = "",
        ttl_hours: int | None = None,
    ) -> int:
        expires = None
        if ttl_hours:
            expires = (
                datetime.now(timezone.utc) + timedelta(hours=ttl_hours)
            ).isoformat()
        elif confidence != "user_stated":
            expires = (
                datetime.now(timezone.utc)
                + timedelta(hours=settings.memory.fact_staleness_hours)
            ).isoformat()

        fact_id = await db.insert("facts", {
            "topic": topic.lower().strip(),
            "content": content,
            "confidence": confidence,
            "source": source,
            "expires_at": expires,
        })
        logger.info("Fact stored [%s]: %s (confidence=%s)", topic, content[:80], confidence)
        return fact_id

    async def get_facts(
        self,
        topic: str | None = None,
        confidence: str | None = None,
        include_expired: bool = False,
    ) -> list[dict]:
        conditions = []
        params: list = []

        if topic:
            conditions.append("topic LIKE ?")
            params.append(f"%{topic.lower().strip()}%")
        if confidence:
            conditions.append("confidence = ?")
            params.append(confidence)
        if not include_expired:
            conditions.append(
                "(expires_at IS NULL OR expires_at > datetime('now'))"
            )

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
        return await db.fetch_all(
            f"SELECT * FROM facts {where} ORDER BY updated_at DESC",
            tuple(params),
        )

    async def get_relevant_facts(self, query: str, limit: int = 10) -> list[dict]:
        """Get facts relevant to a query by keyword matching."""
        keywords = [w.lower().strip() for w in query.split() if len(w) > 3]
        if not keywords:
            return []

        conditions = " OR ".join(
            ["topic LIKE ? OR content LIKE ?"] * len(keywords)
        )
        params: list = []
        for kw in keywords:
            params.extend([f"%{kw}%", f"%{kw}%"])

        return await db.fetch_all(
            f"""SELECT * FROM facts
                WHERE ({conditions})
                  AND (expires_at IS NULL OR expires_at > datetime('now'))
                ORDER BY
                  CASE confidence
                    WHEN 'verified' THEN 1
                    WHEN 'user_stated' THEN 2
                    WHEN 'unverified' THEN 3
                    ELSE 4
                  END,
                  updated_at DESC
                LIMIT ?""",
            (*params, limit),
        )

    async def update_confidence(self, fact_id: int, confidence: str) -> None:
        await db.execute(
            "UPDATE facts SET confidence = ?, updated_at = datetime('now') WHERE id = ?",
            (confidence, fact_id),
        )

    async def mark_stale(self) -> int:
        """Mark expired facts as outdated. Returns count of affected rows."""
        cursor = await db.execute(
            """UPDATE facts
               SET confidence = 'outdated', updated_at = datetime('now')
               WHERE expires_at IS NOT NULL
                 AND expires_at <= datetime('now')
                 AND confidence != 'outdated'"""
        )
        count = cursor.rowcount
        if count:
            logger.info("Marked %d facts as outdated", count)
        return count

    async def format_for_context(self, facts: list[dict]) -> str:
        """Format facts as context string for the LLM."""
        if not facts:
            return ""

        lines = ["[Known Facts]"]
        for f in facts:
            tag = f["confidence"].upper()
            lines.append(f"- [{tag}] {f['topic']}: {f['content']}")
        return "\n".join(lines)


fact_store = FactStore()
