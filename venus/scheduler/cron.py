"""
Venus Agent — Scheduler

Periodic tasks: opportunity scanning, daily briefings, fact refresh.
All driven by asyncio — no external cron needed.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone

from venus.config import settings

logger = logging.getLogger(__name__)


class Scheduler:
    """Asyncio-based task scheduler for periodic operations."""

    def __init__(self) -> None:
        self._tasks: list[asyncio.Task] = []
        self._running = False
        self._bot_app = None  # Set after bot starts

    def set_bot_app(self, app) -> None:
        """Set the Telegram bot application for sending messages."""
        self._bot_app = app

    async def start(self) -> None:
        """Start all scheduled tasks."""
        if not settings.scheduler.enabled:
            logger.info("Scheduler disabled via config")
            return

        self._running = True

        # Opportunity scan
        self._tasks.append(
            asyncio.create_task(
                self._periodic_scan(),
                name="periodic_scan",
            )
        )

        # Daily briefing
        self._tasks.append(
            asyncio.create_task(
                self._daily_briefing(),
                name="daily_briefing",
            )
        )

        # Fact staleness check
        self._tasks.append(
            asyncio.create_task(
                self._fact_refresh(),
                name="fact_refresh",
            )
        )

        logger.info(
            "Scheduler started: scan every %dh, briefing at %d:00",
            settings.scheduler.scan_interval_hours,
            settings.scheduler.daily_briefing_hour,
        )

    async def stop(self) -> None:
        """Stop all scheduled tasks."""
        self._running = False
        for task in self._tasks:
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        self._tasks.clear()
        logger.info("Scheduler stopped")

    async def _periodic_scan(self) -> None:
        """Periodically scan for new opportunities."""
        interval = settings.scheduler.scan_interval_hours * 3600

        # Initial delay: wait 60s after startup before first scan
        await asyncio.sleep(60)

        while self._running:
            try:
                logger.info("Starting scheduled opportunity scan...")
                from venus.core.orchestrator import orchestrator

                response = await orchestrator.process_scheduled_scan()

                # Send results to user via Telegram
                await self._notify_user(f"🔄 *Scan Automatico Completato*\n\n{response}")

                logger.info("Scheduled scan complete")
            except Exception as e:
                logger.error("Scheduled scan failed: %s", e, exc_info=True)

            await asyncio.sleep(interval)

    async def _daily_briefing(self) -> None:
        """Send a daily briefing at the configured hour."""
        while self._running:
            now = datetime.now()
            target_hour = settings.scheduler.daily_briefing_hour

            # Calculate seconds until next briefing
            if now.hour < target_hour:
                next_run = now.replace(hour=target_hour, minute=0, second=0, microsecond=0)
            else:
                # Tomorrow
                next_run = now.replace(hour=target_hour, minute=0, second=0, microsecond=0)
                next_run = next_run.replace(day=now.day + 1)

            wait_seconds = (next_run - now).total_seconds()
            logger.debug("Next briefing in %.0f seconds", wait_seconds)

            await asyncio.sleep(max(wait_seconds, 60))

            if not self._running:
                break

            try:
                logger.info("Generating daily briefing...")
                from venus.tools.trend_analyzer import get_daily_summary
                from venus.telegram.formatters import format_briefing

                data = await get_daily_summary()
                briefing = format_briefing(data)

                await self._notify_user(briefing, parse_mode="MarkdownV2")
                logger.info("Daily briefing sent")
            except Exception as e:
                logger.error("Daily briefing failed: %s", e, exc_info=True)

    async def _fact_refresh(self) -> None:
        """Periodically mark stale facts as outdated."""
        while self._running:
            await asyncio.sleep(3600)  # Check every hour

            if not self._running:
                break

            try:
                from venus.memory.fact_store import fact_store
                count = await fact_store.mark_stale()
                if count:
                    logger.info("Fact refresh: %d facts marked as outdated", count)
            except Exception as e:
                logger.error("Fact refresh failed: %s", e, exc_info=True)

    async def _notify_user(self, text: str, parse_mode: str | None = None) -> None:
        """Send a notification to all allowed users."""
        if not self._bot_app:
            logger.warning("Cannot notify: bot app not set")
            return

        from venus.telegram.formatters import split_message

        for user_id in settings.telegram.allowed_users:
            try:
                for chunk in split_message(text):
                    kwargs = {"chat_id": user_id, "text": chunk}
                    if parse_mode:
                        kwargs["parse_mode"] = parse_mode
                    await self._bot_app.bot.send_message(**kwargs)
            except Exception as e:
                logger.error("Failed to notify user %d: %s", user_id, e)
                # Retry without formatting
                if parse_mode:
                    try:
                        plain = text.replace("*", "").replace("\\", "").replace("`", "")
                        for chunk in split_message(plain):
                            await self._bot_app.bot.send_message(
                                chat_id=user_id, text=chunk
                            )
                    except Exception as e2:
                        logger.error("Fallback notify also failed: %s", e2)


scheduler = Scheduler()
