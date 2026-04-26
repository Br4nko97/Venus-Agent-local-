"""
Venus Agent — Opportunity Database Tool

CRUD operations for tracked business opportunities.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from venus.memory.database import db
from venus.tools.registry import registry

logger = logging.getLogger(__name__)


@registry.register(
    name="save_opportunity",
    description="Save a new business opportunity to the database. Use this whenever you find an interesting opportunity, contest, collaboration, or money-making idea.",
    parameters=[
        {"name": "title", "type": "string", "description": "Short descriptive title", "required": True},
        {"name": "description", "type": "string", "description": "Detailed description of the opportunity", "required": True},
        {"name": "source_url", "type": "string", "description": "URL where this was found", "default": "", "required": False},
        {"name": "category", "type": "string", "description": "Category", "enum": ["ai_ml", "saas", "crypto_web3", "freelance", "trending", "no_code_automation", "contest", "collaboration", "general"], "default": "general", "required": False},
        {"name": "urgency", "type": "string", "description": "How urgent/time-sensitive", "enum": ["low", "medium", "high", "critical"], "default": "medium", "required": False},
        {"name": "potential_value", "type": "string", "description": "Estimated potential value or reward", "default": "", "required": False},
    ],
)
async def save_opportunity(
    title: str,
    description: str,
    source_url: str = "",
    category: str = "general",
    urgency: str = "medium",
    potential_value: str = "",
) -> dict:
    opp_id = await db.insert("opportunities", {
        "title": title,
        "description": description,
        "source_url": source_url,
        "category": category,
        "urgency": urgency,
        "potential_value": potential_value,
        "status": "new",
    })
    logger.info("Opportunity saved #%d: %s [%s/%s]", opp_id, title, category, urgency)
    return {"id": opp_id, "status": "saved", "title": title}


@registry.register(
    name="list_opportunities",
    description="List business opportunities from the database. Filter by status, category, or urgency.",
    parameters=[
        {"name": "status", "type": "string", "description": "Filter by status", "enum": ["new", "evaluated", "in_progress", "dismissed", "completed", "all"], "default": "all", "required": False},
        {"name": "category", "type": "string", "description": "Filter by category (or 'all')", "default": "all", "required": False},
        {"name": "limit", "type": "integer", "description": "Maximum results", "default": 10, "required": False},
    ],
)
async def list_opportunities(status: str = "all", category: str = "all", limit: int = 10) -> dict:
    conditions = []
    params: list = []

    if status != "all":
        conditions.append("status = ?")
        params.append(status)
    if category != "all":
        conditions.append("category = ?")
        params.append(category)

    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    params.append(limit)

    results = await db.fetch_all(
        f"SELECT * FROM opportunities {where} ORDER BY created_at DESC LIMIT ?",
        tuple(params),
    )

    return {"opportunities": results, "count": len(results)}


@registry.register(
    name="update_opportunity",
    description="Update the status or notes of an existing opportunity.",
    parameters=[
        {"name": "opportunity_id", "type": "integer", "description": "The opportunity ID", "required": True},
        {"name": "status", "type": "string", "description": "New status", "enum": ["new", "evaluated", "in_progress", "dismissed", "completed"], "required": False},
        {"name": "notes", "type": "string", "description": "Additional notes", "required": False},
    ],
)
async def update_opportunity(
    opportunity_id: int,
    status: str | None = None,
    notes: str | None = None,
) -> dict:
    opp = await db.fetch_one("SELECT * FROM opportunities WHERE id = ?", (opportunity_id,))
    if not opp:
        return {"error": f"Opportunity #{opportunity_id} not found"}

    updates = ["updated_at = datetime('now')"]
    params: list = []

    if status:
        updates.append("status = ?")
        params.append(status)
    if notes:
        updates.append("notes = ?")
        params.append(notes)

    params.append(opportunity_id)
    await db.execute(
        f"UPDATE opportunities SET {', '.join(updates)} WHERE id = ?",
        tuple(params),
    )

    return {"status": "updated", "id": opportunity_id}


@registry.register(
    name="get_opportunity_stats",
    description="Get statistics about tracked opportunities: counts by status, category, and urgency.",
    parameters=[],
)
async def get_opportunity_stats() -> dict:
    total = await db.fetch_one("SELECT COUNT(*) as cnt FROM opportunities")
    by_status = await db.fetch_all(
        "SELECT status, COUNT(*) as cnt FROM opportunities GROUP BY status"
    )
    by_category = await db.fetch_all(
        "SELECT category, COUNT(*) as cnt FROM opportunities GROUP BY category ORDER BY cnt DESC"
    )
    by_urgency = await db.fetch_all(
        "SELECT urgency, COUNT(*) as cnt FROM opportunities GROUP BY urgency"
    )

    return {
        "total": total["cnt"] if total else 0,
        "by_status": {r["status"]: r["cnt"] for r in by_status},
        "by_category": {r["category"]: r["cnt"] for r in by_category},
        "by_urgency": {r["urgency"]: r["cnt"] for r in by_urgency},
    }
