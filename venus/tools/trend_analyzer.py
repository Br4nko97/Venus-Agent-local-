"""
Venus Agent — Trend Analyzer Tool

Analyzes collected data to identify patterns and emerging trends.
Compares current findings against historical data.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone, timedelta

from venus.memory.database import db
from venus.tools.registry import registry

logger = logging.getLogger(__name__)


@registry.register(
    name="analyze_trends",
    description="Analyze recent opportunities and news to identify emerging trends, patterns, and recurring themes. Compares against historical data to highlight what's genuinely new vs old news.",
    parameters=[
        {"name": "days_back", "type": "integer", "description": "How many days of data to analyze", "default": 7, "required": False},
        {"name": "category", "type": "string", "description": "Filter by category (or 'all')", "default": "all", "required": False},
    ],
)
async def analyze_trends(days_back: int = 7, category: str = "all") -> dict:
    cutoff = (datetime.now(timezone.utc) - timedelta(days=days_back)).isoformat()

    # Get recent opportunities
    if category == "all":
        recent_opps = await db.fetch_all(
            "SELECT * FROM opportunities WHERE created_at >= ? ORDER BY created_at DESC",
            (cutoff,),
        )
    else:
        recent_opps = await db.fetch_all(
            "SELECT * FROM opportunities WHERE created_at >= ? AND category = ? ORDER BY created_at DESC",
            (cutoff, category),
        )

    # Get older opportunities for comparison
    older_cutoff = (
        datetime.now(timezone.utc) - timedelta(days=days_back * 2)
    ).isoformat()
    older_opps = await db.fetch_all(
        "SELECT * FROM opportunities WHERE created_at >= ? AND created_at < ? ORDER BY created_at DESC",
        (older_cutoff, cutoff),
    )

    # Basic keyword frequency analysis
    def extract_keywords(opps: list[dict]) -> dict[str, int]:
        freq: dict[str, int] = {}
        stopwords = {"the", "a", "an", "in", "on", "at", "to", "for", "of", "is", "and", "or", "with", "that", "this", "it"}
        for opp in opps:
            words = (opp.get("title", "") + " " + opp.get("description", "")).lower().split()
            for w in words:
                w = w.strip(".,!?;:()[]{}\"'")
                if len(w) > 3 and w not in stopwords:
                    freq[w] = freq.get(w, 0) + 1
        return dict(sorted(freq.items(), key=lambda x: -x[1])[:30])

    recent_keywords = extract_keywords(recent_opps)
    older_keywords = extract_keywords(older_opps)

    # Find new/emerging keywords
    emerging = {
        k: v for k, v in recent_keywords.items()
        if k not in older_keywords or v > older_keywords.get(k, 0) * 1.5
    }

    # Category distribution
    category_counts: dict[str, int] = {}
    for opp in recent_opps:
        cat = opp.get("category", "unknown")
        category_counts[cat] = category_counts.get(cat, 0) + 1

    # Status distribution
    status_counts: dict[str, int] = {}
    for opp in recent_opps:
        st = opp.get("status", "unknown")
        status_counts[st] = status_counts.get(st, 0) + 1

    return {
        "period": f"Last {days_back} days",
        "total_opportunities": len(recent_opps),
        "previous_period_total": len(older_opps),
        "growth": len(recent_opps) - len(older_opps),
        "top_keywords": dict(list(recent_keywords.items())[:15]),
        "emerging_keywords": dict(list(emerging.items())[:10]),
        "category_distribution": category_counts,
        "status_distribution": status_counts,
        "high_urgency_count": sum(1 for o in recent_opps if o.get("urgency") in ("high", "critical")),
    }


@registry.register(
    name="get_daily_summary",
    description="Generate a daily summary of opportunities found, trends detected, and pending actions.",
    parameters=[],
)
async def get_daily_summary() -> dict:
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")

    # Today's opportunities
    today_opps = await db.fetch_all(
        "SELECT * FROM opportunities WHERE date(created_at) = ? ORDER BY urgency DESC",
        (today,),
    )

    # Pending (new/evaluated)
    pending = await db.fetch_all(
        "SELECT * FROM opportunities WHERE status IN ('new','evaluated') ORDER BY urgency DESC, created_at DESC LIMIT 10"
    )

    # In progress
    in_progress = await db.fetch_all(
        "SELECT * FROM opportunities WHERE status = 'in_progress' ORDER BY updated_at DESC"
    )

    return {
        "date": today,
        "new_today": len(today_opps),
        "today_opportunities": today_opps[:10],
        "pending_review": [{"title": o["title"], "urgency": o["urgency"], "category": o["category"], "id": o["id"]} for o in pending],
        "in_progress": [{"title": o["title"], "status": o["status"], "id": o["id"]} for o in in_progress],
        "pending_count": len(pending),
        "in_progress_count": len(in_progress),
    }
