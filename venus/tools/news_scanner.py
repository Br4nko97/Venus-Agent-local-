"""
Venus Agent — News Scanner Tool

Multi-source news aggregation with deduplication and categorization.
"""

from __future__ import annotations

import asyncio
import logging
import hashlib

from ddgs import DDGS

from venus.config import settings
from venus.tools.registry import registry

logger = logging.getLogger(__name__)

# Categories with associated search queries
SCAN_CATEGORIES = {
    "ai_ml": [
        "AI startup opportunities 2026",
        "new AI tools for developers",
        "AI business ideas trending",
    ],
    "saas": [
        "micro SaaS ideas trending",
        "SaaS opportunities for solo developers",
        "profitable side projects software",
    ],
    "crypto_web3": [
        "crypto opportunities developers 2026",
        "web3 developer grants bounties",
        "blockchain hackathon prizes",
    ],
    "freelance": [
        "high paying freelance developer projects",
        "coding contest prize money 2026",
        "developer bounties open source",
    ],
    "trending": [
        "trending tech products this week",
        "viral apps this week",
        "new product hunt launches popular",
    ],
    "no_code_automation": [
        "automation business ideas",
        "API business opportunities",
        "developer tools market gaps",
    ],
}


def _scan_category_sync(category: str, queries: list[str], max_per_query: int) -> list[dict]:
    """Run multiple searches for a category — synchronous, thread-pooled."""
    results = []
    seen_urls = set()

    with DDGS() as ddgs:
        for query in queries:
            try:
                raw = list(ddgs.news(query, region=settings.search.region, max_results=max_per_query))
                for r in raw:
                    url = r.get("url", "")
                    if url and url not in seen_urls:
                        seen_urls.add(url)
                        results.append({
                            "title": r.get("title", ""),
                            "url": url,
                            "snippet": r.get("body", ""),
                            "source": r.get("source", ""),
                            "date": r.get("date", ""),
                            "category": category,
                        })
            except Exception as e:
                logger.warning("News scan failed for query '%s': %s", query, e)
                continue

    return results


@registry.register(
    name="scan_opportunities",
    description="Scan multiple categories for business opportunities, trending topics, and money-making ideas. Categories: ai_ml, saas, crypto_web3, freelance, trending, no_code_automation. Use 'all' to scan everything.",
    parameters=[
        {"name": "categories", "type": "string", "description": "Comma-separated categories or 'all'", "default": "all", "required": False},
        {"name": "max_per_query", "type": "integer", "description": "Max results per search query", "default": 5, "required": False},
    ],
)
async def scan_opportunities(categories: str = "all", max_per_query: int = 5) -> dict:
    if categories == "all":
        cats = SCAN_CATEGORIES
    else:
        cat_list = [c.strip() for c in categories.split(",")]
        cats = {k: v for k, v in SCAN_CATEGORIES.items() if k in cat_list}

    if not cats:
        return {"error": f"No valid categories. Available: {list(SCAN_CATEGORIES.keys())}"}

    loop = asyncio.get_event_loop()

    # Run each category in parallel
    tasks = []
    for cat_name, queries in cats.items():
        tasks.append(
            loop.run_in_executor(None, _scan_category_sync, cat_name, queries, max_per_query)
        )

    all_results_lists = await asyncio.gather(*tasks, return_exceptions=True)

    # Merge and deduplicate
    all_results: list[dict] = []
    seen: set[str] = set()

    for result_list in all_results_lists:
        if isinstance(result_list, Exception):
            logger.error("Category scan failed: %s", result_list)
            continue
        for r in result_list:
            url_hash = hashlib.md5(r["url"].encode()).hexdigest()
            if url_hash not in seen:
                seen.add(url_hash)
                all_results.append(r)

    # Sort by date (newest first)
    all_results.sort(key=lambda x: x.get("date", ""), reverse=True)

    return {
        "results": all_results,
        "total": len(all_results),
        "categories_scanned": list(cats.keys()),
    }
