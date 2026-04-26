"""
Venus Agent — Telegram Formatters

Utilities for formatting messages for Telegram's MarkdownV2.
Handles escaping, splitting long messages, and opportunity cards.
"""

from __future__ import annotations

import re


# Characters that must be escaped in Telegram MarkdownV2
_ESCAPE_CHARS = r'_*[]()~`>#+-=|{}.!'


def escape_md(text: str) -> str:
    """Escape special characters for Telegram MarkdownV2."""
    return re.sub(r'([' + re.escape(_ESCAPE_CHARS) + r'])', r'\\\1', text)


def format_opportunity_card(opp: dict) -> str:
    """Format an opportunity as a nice Telegram message."""
    urgency_emoji = {
        "low": "🟢",
        "medium": "🟡",
        "high": "🟠",
        "critical": "🔴",
    }
    status_emoji = {
        "new": "🆕",
        "evaluated": "📋",
        "in_progress": "🔄",
        "dismissed": "❌",
        "completed": "✅",
    }

    emoji = urgency_emoji.get(opp.get("urgency", "medium"), "🟡")
    st_emoji = status_emoji.get(opp.get("status", "new"), "🆕")

    lines = [
        f"{emoji} *{escape_md(opp.get('title', 'No title'))}*",
        f"📂 Categoria: `{escape_md(opp.get('category', 'general'))}`",
        f"📊 Status: {st_emoji} `{escape_md(opp.get('status', 'new'))}`",
    ]

    if opp.get("potential_value"):
        lines.append(f"💰 Valore: {escape_md(opp['potential_value'])}")
    if opp.get("description"):
        desc = opp["description"][:200]
        if len(opp["description"]) > 200:
            desc += "..."
        lines.append(f"\n{escape_md(desc)}")
    if opp.get("source_url"):
        lines.append(f"\n🔗 [Fonte]({opp['source_url']})")

    return "\n".join(lines)


def split_message(text: str, max_length: int = 4000) -> list[str]:
    """Split a long message into chunks for Telegram (max 4096 chars).

    Tries to split at paragraph boundaries, then sentence boundaries.
    """
    if len(text) <= max_length:
        return [text]

    chunks: list[str] = []
    remaining = text

    while remaining:
        if len(remaining) <= max_length:
            chunks.append(remaining)
            break

        # Try to split at double newline
        split_at = remaining.rfind("\n\n", 0, max_length)
        if split_at == -1 or split_at < max_length // 2:
            # Try single newline
            split_at = remaining.rfind("\n", 0, max_length)
        if split_at == -1 or split_at < max_length // 2:
            # Try sentence boundary
            split_at = remaining.rfind(". ", 0, max_length)
            if split_at != -1:
                split_at += 1  # Include the period
        if split_at == -1 or split_at < max_length // 2:
            # Hard split
            split_at = max_length

        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()

    return chunks


def format_briefing(data: dict) -> str:
    """Format a daily briefing message."""
    lines = [
        "☀️ *BRIEFING GIORNALIERO*\n",
        f"📅 {escape_md(data.get('date', 'oggi'))}\n",
    ]

    if data.get("new_today", 0) > 0:
        lines.append(f"🆕 *{data['new_today']}* nuove opportunità trovate oggi\n")
    else:
        lines.append("📭 Nessuna nuova opportunità oggi\n")

    if data.get("pending_review"):
        lines.append("📋 *Da Valutare:*")
        for opp in data["pending_review"][:5]:
            urgency_dot = {"low": "🟢", "medium": "🟡", "high": "🟠", "critical": "🔴"}.get(opp.get("urgency", "medium"), "🟡")
            lines.append(f"  {urgency_dot} {escape_md(opp.get('title', '?'))} \\[{escape_md(opp.get('category', ''))}\\]")
        lines.append("")

    if data.get("in_progress"):
        lines.append("🔄 *In Corso:*")
        for opp in data["in_progress"][:5]:
            lines.append(f"  • {escape_md(opp.get('title', '?'))}")
        lines.append("")

    pending_n = data.get("pending_count", 0)
    progress_n = data.get("in_progress_count", 0)
    lines.append(
        f"📊 Totale: {pending_n} in attesa \\| {progress_n} in corso"
    )

    return "\n".join(lines)
