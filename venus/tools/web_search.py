"""
Venus Agent — Web Search Tool

DuckDuckGo search via ddgs library — zero API key, free, async-wrapped.
Supports text search, news search, and result caching.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
import time
from functools import lru_cache

from ddgs import DDGS

from venus.config import settings
from venus.tools.registry import registry

logger = logging.getLogger(__name__)

# Simple in-memory cache: {hash: (timestamp, results)}
_search_cache: dict[str, tuple[float, list[dict]]] = {}
_CACHE_TTL = 300  # 5 minutes


def _cache_key(query: str, search_type: str) -> str:
    return hashlib.md5(f"{search_type}:{query}".encode()).hexdigest()


def _get_cached(key: str) -> list[dict] | None:
    if key in _search_cache:
        ts, results = _search_cache[key]
        if time.time() - ts < _CACHE_TTL:
            return results
        del _search_cache[key]
    return None


def _set_cache(key: str, results: list[dict]) -> None:
    # Keep cache small
    if len(_search_cache) > 100:
        oldest = min(_search_cache, key=lambda k: _search_cache[k][0])
        del _search_cache[oldest]
    _search_cache[key] = (time.time(), results)


def _search_sync(query: str, max_results: int, region: str) -> list[dict]:
    """Synchronous DuckDuckGo search (runs in thread pool)."""
    with DDGS() as ddgs:
        raw = list(ddgs.text(query, region=region, max_results=max_results))
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("href", ""),
            "snippet": r.get("body", ""),
        }
        for r in raw
    ]


def _news_sync(query: str, max_results: int, region: str) -> list[dict]:
    """Synchronous DuckDuckGo news search."""
    with DDGS() as ddgs:
        raw = list(ddgs.news(query, region=region, max_results=max_results))
    return [
        {
            "title": r.get("title", ""),
            "url": r.get("url", ""),
            "snippet": r.get("body", ""),
            "source": r.get("source", ""),
            "date": r.get("date", ""),
        }
        for r in raw
    ]


@registry.register(
    name="web_search",
    description="Search the web using DuckDuckGo. Returns titles, URLs, and snippets. Use this to find current information, opportunities, trends, news, and any online content.",
    parameters=[
        {"name": "query", "type": "string", "description": "The search query", "required": True},
        {"name": "max_results", "type": "integer", "description": "Maximum number of results (1-20)", "default": 5, "required": False},
    ],
)
async def web_search(query: str, max_results: int = 5) -> dict:
    max_results = min(max(1, max_results), 20)
    region = settings.search.region

    key = _cache_key(query, "text")
    cached = _get_cached(key)
    if cached:
        logger.debug("Web search cache hit: %s", query)
        return {"results": cached[:max_results], "cached": True}

    loop = asyncio.get_event_loop()
    try:
        results = await loop.run_in_executor(
            None, _search_sync, query, max_results, region
        )
        _set_cache(key, results)
        return {"results": results, "cached": False}
    except Exception as e:
        logger.error("Web search failed for '%s': %s", query, e)
        return {"results": [], "error": str(e)}


@registry.register(
    name="news_search",
    description="Search for recent news articles using DuckDuckGo News. Returns titles, URLs, snippets, sources, and dates. Use this to find latest news, trending topics, and breaking stories.",
    parameters=[
        {"name": "query", "type": "string", "description": "The news search query", "required": True},
        {"name": "max_results", "type": "integer", "description": "Maximum number of results (1-20)", "default": 5, "required": False},
    ],
)
async def news_search(query: str, max_results: int = 5) -> dict:
    max_results = min(max(1, max_results), 20)
    region = settings.search.region

    key = _cache_key(query, "news")
    cached = _get_cached(key)
    if cached:
        return {"results": cached[:max_results], "cached": True}

    loop = asyncio.get_event_loop()
    try:
        results = await loop.run_in_executor(
            None, _news_sync, query, max_results, region
        )
        _set_cache(key, results)
        return {"results": results, "cached": False}
    except Exception as e:
        logger.error("News search failed for '%s': %s", query, e)
        return {"results": [], "error": str(e)}
