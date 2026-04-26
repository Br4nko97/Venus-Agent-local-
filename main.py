"""
Venus Agent — Main Entry Point

Initializes all subsystems and starts the Telegram bot.
"""

from __future__ import annotations

import asyncio
import logging
import sys

from venus.config import settings

logger = logging.getLogger(__name__)


async def startup() -> None:
    """Initialize all subsystems."""
    # 1. Setup logging
    settings.setup_logging()
    logger.info("=" * 60)
    logger.info("  🚀 Venus Agent starting up...")
    logger.info("=" * 60)

    # 2. Create data directories
    (settings.project_root / "data").mkdir(exist_ok=True)
    (settings.project_root / "exports").mkdir(exist_ok=True)

    # 3. Initialize database
    from venus.memory.database import db
    await db.connect()
    logger.info("✅ Database connected")

    # 4. Check Ollama connectivity
    from venus.llm.client import llm_client
    if await llm_client.is_available():
        logger.info("✅ Ollama connected at %s (model: %s)", settings.llm.base_url, settings.llm.model)
    else:
        logger.error("❌ Ollama not available at %s", settings.llm.base_url)
        logger.error("   Make sure Ollama is running: ollama serve")
        logger.error("   And the model is pulled: ollama pull %s", settings.llm.model)
        sys.exit(1)

    # 5. Import tools to trigger registration
    import venus.tools.web_search      # noqa: F401
    import venus.tools.web_scraper     # noqa: F401
    import venus.tools.file_system     # noqa: F401
    import venus.tools.audio_transcriber  # noqa: F401
    import venus.tools.news_scanner    # noqa: F401
    import venus.tools.trend_analyzer  # noqa: F401
    import venus.tools.opportunity_db  # noqa: F401

    from venus.tools.registry import registry
    tool_count = len(registry.get_all_tools())
    logger.info("✅ Tool registry: %d tools registered", tool_count)
    for tool in registry.get_all_tools():
        logger.info("   🔧 %s", tool.name)

    # 6. Start scheduler
    from venus.scheduler.cron import scheduler
    await scheduler.start()
    logger.info("✅ Scheduler initialized")

    logger.info("=" * 60)
    logger.info("  ✅ Venus Agent ready! Waiting for Telegram messages...")
    logger.info("=" * 60)


async def shutdown() -> None:
    """Graceful shutdown."""
    logger.info("Shutting down Venus Agent...")

    from venus.scheduler.cron import scheduler
    await scheduler.stop()

    from venus.memory.database import db
    await db.close()

    logger.info("Venus Agent stopped. Ciao bro! 👋")


def main() -> None:
    """Main entry point."""
    # Run startup in the event loop
    loop = asyncio.new_event_loop()

    try:
        loop.run_until_complete(startup())
    except SystemExit:
        return
    except Exception as e:
        print(f"❌ Startup failed: {e}")
        return
    finally:
        loop.close()

    # Create and run Telegram bot (this blocks until stopped)
    from venus.telegram.bot import create_bot_application
    from venus.scheduler.cron import scheduler

    try:
        app = create_bot_application()
        scheduler.set_bot_app(app)

        logger.info("Starting Telegram polling...")
        app.run_polling(
            drop_pending_updates=True,
            close_loop=False,
        )
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.error("Bot crashed: %s", e, exc_info=True)
    finally:
        # Shutdown
        loop = asyncio.new_event_loop()
        loop.run_until_complete(shutdown())
        loop.close()


if __name__ == "__main__":
    main()
