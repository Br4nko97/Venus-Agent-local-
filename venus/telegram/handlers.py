"""
Venus Agent — Telegram Handlers

All message and command handlers for the Telegram bot.
"""

from __future__ import annotations

import logging
import tempfile
from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes
from telegram.constants import ChatAction

from venus.config import settings
from venus.core.orchestrator import orchestrator
from venus.tools.audio_transcriber import transcribe_telegram_voice
from venus.tools.trend_analyzer import get_daily_summary
from venus.tools.opportunity_db import list_opportunities, get_opportunity_stats
from venus.memory.conversation import conversation_memory
from venus.telegram.formatters import (
    split_message,
    format_briefing,
    format_opportunity_card,
    escape_md,
)

logger = logging.getLogger(__name__)


def _is_allowed(user_id: int) -> bool:
    """Check if user is in the whitelist."""
    return user_id in settings.telegram.allowed_users


# ── Command Handlers ──


async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        await update.message.reply_text("⛔ Accesso non autorizzato.")
        return

    name = settings.agent.name
    await update.message.reply_text(
        f"Yo! 🚀 Sono *{name}*, il tuo braccio destro digitale per il business\\.\n\n"
        f"Ecco cosa posso fare per te, bro:\n\n"
        f"🔍 Cercare opportunità online in tempo reale\n"
        f"📊 Analizzare trend e pattern di mercato\n"
        f"💡 Proporti idee di guadagno prima degli altri\n"
        f"🎤 Ascoltare i tuoi messaggi vocali\n"
        f"📁 Gestire file e documenti\n"
        f"🤖 Delegare task ai miei sub\\-agent per lavorare più veloce\n\n"
        f"Scrivimi o mandami un vocale, e iniziamo a fare business\\! 💪",
        parse_mode="MarkdownV2",
    )


async def cmd_scan(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return

    await update.message.reply_chat_action(ChatAction.TYPING)
    await update.message.reply_text("🔍 Sto scansionando tutte le categorie... dammi un momento bro 🚀")

    try:
        response = await orchestrator.process_scheduled_scan()
        for chunk in split_message(response):
            await update.message.reply_text(chunk)
    except Exception as e:
        logger.error("Scan command failed: %s", e, exc_info=True)
        await update.message.reply_text(f"❌ Errore durante lo scan: {e}")


async def cmd_opportunities(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return

    await update.message.reply_chat_action(ChatAction.TYPING)

    result = await list_opportunities(status="all", limit=10)
    opps = result.get("opportunities", [])

    if not opps:
        await update.message.reply_text("📭 Nessuna opportunità salvata ancora. Prova con /scan!")
        return

    for opp in opps[:5]:
        card = format_opportunity_card(opp)
        try:
            await update.message.reply_text(card, parse_mode="MarkdownV2")
        except Exception:
            # Fallback to plain text if formatting fails
            await update.message.reply_text(
                f"📌 {opp.get('title', '?')}\n"
                f"Categoria: {opp.get('category', '?')} | Status: {opp.get('status', '?')}\n"
                f"{opp.get('description', '')[:200]}"
            )

    if len(opps) > 5:
        await update.message.reply_text(f"... e altre {len(opps) - 5} opportunità. Chiedimi di più!")


async def cmd_status(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return

    await update.message.reply_chat_action(ChatAction.TYPING)

    from venus.llm.client import llm_client
    ollama_ok = await llm_client.is_available()

    stats = await get_opportunity_stats()

    status_text = (
        f"🤖 *{escape_md(settings.agent.name)} Status*\n\n"
        f"🟢 Ollama: {'Online' if ollama_ok else '🔴 Offline'}\n"
        f"🧠 Modello: `{escape_md(settings.llm.model)}`\n"
        f"📊 Opportunità totali: {stats.get('total', 0)}\n"
    )

    by_status = stats.get("by_status", {})
    if by_status:
        status_text += "\n📋 Per status:\n"
        for s, c in by_status.items():
            status_text += f"  • {escape_md(s)}: {c}\n"

    try:
        await update.message.reply_text(status_text, parse_mode="MarkdownV2")
    except Exception:
        await update.message.reply_text(status_text.replace("*", "").replace("`", "").replace("\\", ""))


async def cmd_briefing(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return

    await update.message.reply_chat_action(ChatAction.TYPING)

    data = await get_daily_summary()
    briefing = format_briefing(data)

    try:
        await update.message.reply_text(briefing, parse_mode="MarkdownV2")
    except Exception:
        # Fallback
        await update.message.reply_text(briefing.replace("*", "").replace("\\", ""))


async def cmd_forget(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not _is_allowed(update.effective_user.id):
        return

    await conversation_memory.reset()
    await update.message.reply_text("🧹 Conversazione resettata! Ricominciamo da zero, bro 💪")


# ── Message Handlers ──


async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle text messages from the user."""
    if not _is_allowed(update.effective_user.id):
        return

    user_text = update.message.text
    if not user_text:
        return

    logger.info("User message: %s", user_text[:100])
    await update.message.reply_chat_action(ChatAction.TYPING)

    try:
        response = await orchestrator.process_message(user_text)

        for chunk in split_message(response):
            await update.message.reply_text(chunk)
            # Keep typing indicator for multi-part messages
            if len(split_message(response)) > 1:
                await update.message.reply_chat_action(ChatAction.TYPING)

    except Exception as e:
        logger.error("Error processing message: %s", e, exc_info=True)
        await update.message.reply_text(
            f"❌ Bro, c'è stato un errore: {str(e)[:200]}\nRiprova tra un attimo!"
        )


async def handle_voice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle voice messages: download → transcribe → process."""
    if not _is_allowed(update.effective_user.id):
        return

    logger.info("Voice message received")
    await update.message.reply_chat_action(ChatAction.TYPING)

    try:
        # Download voice file
        voice = update.message.voice or update.message.audio
        if not voice:
            await update.message.reply_text("❌ Non riesco a leggere questo file audio.")
            return

        file = await context.bot.get_file(voice.file_id)

        # Save to temp file
        suffix = ".ogg" if update.message.voice else ".mp3"
        with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
            await file.download_to_drive(tmp.name)
            tmp_path = tmp.name

        # Transcribe
        transcription = await transcribe_telegram_voice(tmp_path)
        logger.info("Transcription: %s", transcription[:100])

        # Clean up temp file
        try:
            Path(tmp_path).unlink()
        except OSError:
            pass

        if transcription.startswith("["):
            # Error or unclear audio
            await update.message.reply_text(transcription)
            return

        # Show what we heard
        await update.message.reply_text(f"🎤 Ho sentito: \"{transcription[:200]}\"")
        await update.message.reply_chat_action(ChatAction.TYPING)

        # Process through orchestrator
        response = await orchestrator.process_message(
            user_input=transcription,
            is_audio=True,
            audio_transcription=transcription,
        )

        for chunk in split_message(response):
            await update.message.reply_text(chunk)

    except Exception as e:
        logger.error("Error processing voice message: %s", e, exc_info=True)
        await update.message.reply_text(
            f"❌ Errore nell'elaborazione del vocale: {str(e)[:200]}"
        )
