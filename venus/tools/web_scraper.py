"""
Venus Agent — Web Scraper Tool

Async web scraper using aiohttp + BeautifulSoup4.
Extracts main content, removes clutter, respects timeouts.
"""

from __future__ import annotations

import asyncio
import logging
import re
from urllib.parse import urlparse

import aiohttp
from bs4 import BeautifulSoup

from venus.config import settings
from venus.tools.registry import registry

logger = logging.getLogger(__name__)

# Rotating user agents
_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
]
_ua_index = 0

# Tags to remove (nav, ads, footers, etc.)
_REMOVE_TAGS = [
    "nav", "footer", "header", "aside", "script", "style", "noscript",
    "iframe", "form", "button", "svg", "img", "video", "audio",
]
_REMOVE_CLASSES = [
    "nav", "menu", "sidebar", "footer", "header", "ad", "advertisement",
    "cookie", "popup", "modal", "social", "share", "comment",
]


def _get_ua() -> str:
    global _ua_index
    ua = _USER_AGENTS[_ua_index % len(_USER_AGENTS)]
    _ua_index += 1
    return ua


def _clean_text(text: str) -> str:
    """Clean extracted text: normalize whitespace, remove excessive newlines."""
    text = re.sub(r'\s+', ' ', text)
    text = re.sub(r'\n{3,}', '\n\n', text)
    return text.strip()


def _extract_content(html: str, max_length: int) -> dict:
    """Extract main content from HTML, removing clutter."""
    soup = BeautifulSoup(html, "html.parser")

    # Get title
    title = ""
    title_tag = soup.find("title")
    if title_tag:
        title = title_tag.get_text(strip=True)

    # Get meta description
    meta_desc = ""
    meta = soup.find("meta", attrs={"name": "description"})
    if meta and meta.get("content"):
        meta_desc = meta["content"]

    # Remove clutter tags
    for tag_name in _REMOVE_TAGS:
        for tag in soup.find_all(tag_name):
            tag.decompose()

    # Remove clutter by class/id
    for cls in _REMOVE_CLASSES:
        for tag in soup.find_all(class_=re.compile(cls, re.I)):
            tag.decompose()
        for tag in soup.find_all(id=re.compile(cls, re.I)):
            tag.decompose()

    # Try to find main content area
    main_content = (
        soup.find("main")
        or soup.find("article")
        or soup.find("div", class_=re.compile(r"content|post|entry|article", re.I))
        or soup.find("body")
    )

    if main_content:
        text = main_content.get_text(separator="\n", strip=True)
    else:
        text = soup.get_text(separator="\n", strip=True)

    text = _clean_text(text)
    if len(text) > max_length:
        text = text[:max_length] + "... [truncated]"

    # Extract links
    links = []
    if main_content:
        for a in main_content.find_all("a", href=True, limit=20):
            href = a["href"]
            link_text = a.get_text(strip=True)
            if href.startswith("http") and link_text:
                links.append({"text": link_text, "url": href})

    return {
        "title": title,
        "meta_description": meta_desc,
        "content": text,
        "links": links,
    }


@registry.register(
    name="scrape_webpage",
    description="Fetch and extract the main text content from a webpage URL. Removes navigation, ads, and clutter. Use this to read full articles, product pages, job postings, contest details, etc.",
    parameters=[
        {"name": "url", "type": "string", "description": "The URL to scrape", "required": True},
        {"name": "max_length", "type": "integer", "description": "Maximum content length in characters", "default": 15000, "required": False},
    ],
)
async def scrape_webpage(url: str, max_length: int = 15000) -> dict:
    max_length = min(max_length, settings.search.scraper_max_content)
    timeout = aiohttp.ClientTimeout(total=settings.search.scraper_timeout)

    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https"):
            return {"error": "Invalid URL scheme. Only http/https allowed."}

        headers = {
            "User-Agent": _get_ua(),
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-US,en;q=0.9,it;q=0.8",
        }

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with session.get(url, headers=headers, ssl=False) as resp:
                if resp.status != 200:
                    return {"error": f"HTTP {resp.status}", "url": url}

                content_type = resp.headers.get("Content-Type", "")
                if "text/html" not in content_type and "application/xhtml" not in content_type:
                    return {"error": f"Not an HTML page: {content_type}", "url": url}

                html = await resp.text(errors="replace")

        result = _extract_content(html, max_length)
        result["url"] = url
        result["status"] = "success"
        return result

    except asyncio.TimeoutError:
        return {"error": "Request timed out", "url": url}
    except Exception as e:
        logger.error("Scrape failed for %s: %s", url, e)
        return {"error": str(e), "url": url}
