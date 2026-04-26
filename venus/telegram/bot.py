"""
Venus Agent — Telegram Bot Setup

Initializes the bot, registers handlers, and runs the polling loop.
"""

from __future__ import annotations

import logging

from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
)

from venus.config import settings
from venus.telegram.handlers import (
    cmd_start,
    cmd_scan,
    cmd_opportunities,
    cmd_status,
    cmd_briefing,
    cmd_forget,
    handle_text,
    handle_voice,
)

logger = logging.getLogger(__name__)


def create_bot_application():
    """Create and configure the Telegram bot application."""
    if not settings.telegram.bot_token or settings.telegram.bot_token == "your_bot_token_here":
        raise ValueError(
            "TELEGRAM_BOT_TOKEN not configured! "
            "Set it in .env with your BotFather token."
        )

    app = (
        ApplicationBuilder()
        .token(settings.telegram.bot_token)
        .concurrent_updates(True)
        .build()
    )

    # Register command handlers
    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("scan", cmd_scan))
    app.add_handler(CommandHandler("opportunities", cmd_opportunities))
    app.add_handler(CommandHandler("opps", cmd_opportunities))  # Alias
    app.add_handler(CommandHandler("status", cmd_status))
    app.add_handler(CommandHandler("briefing", cmd_briefing))
    app.add_handler(CommandHandler("forget", cmd_forget))

    # Register message handlers
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, handle_voice))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("Telegram bot configured with %d handlers", len(app.handlers[0]))
    return app
