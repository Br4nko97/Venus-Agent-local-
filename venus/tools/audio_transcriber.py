"""
Venus Agent — Audio Transcriber Tool

Transcribes audio files (voice messages from Telegram) using
Google Web Speech API via the SpeechRecognition library. Free, no API key.
Handles OGG/OGA → WAV conversion via pydub.
"""

from __future__ import annotations

import asyncio
import io
import logging
import tempfile
from pathlib import Path

import speech_recognition as sr
from pydub import AudioSegment

from venus.config import settings
from venus.tools.registry import registry

logger = logging.getLogger(__name__)


def _transcribe_sync(audio_path: str, language: str) -> dict:
    """Synchronous transcription — runs in thread pool."""
    recognizer = sr.Recognizer()

    # Convert to WAV if needed (Telegram sends OGG/OGA)
    path = Path(audio_path)
    suffix = path.suffix.lower()

    if suffix in (".ogg", ".oga", ".opus", ".mp3", ".m4a", ".webm"):
        logger.debug("Converting %s to WAV...", suffix)
        audio = AudioSegment.from_file(str(path))
        wav_buffer = io.BytesIO()
        audio.export(wav_buffer, format="wav")
        wav_buffer.seek(0)
        audio_source = sr.AudioFile(wav_buffer)
    elif suffix == ".wav":
        audio_source = sr.AudioFile(str(path))
    else:
        return {"error": f"Unsupported audio format: {suffix}"}

    with audio_source as source:
        # Adjust for ambient noise
        recognizer.adjust_for_ambient_noise(source, duration=0.5)
        audio_data = recognizer.record(source)

    try:
        text = recognizer.recognize_google(audio_data, language=language)
        return {
            "text": text,
            "language": language,
            "status": "success",
        }
    except sr.UnknownValueError:
        return {
            "text": "",
            "error": "Could not understand the audio",
            "status": "unclear",
        }
    except sr.RequestError as e:
        return {
            "text": "",
            "error": f"Speech recognition service error: {e}",
            "status": "error",
        }


@registry.register(
    name="transcribe_audio",
    description="Transcribe an audio file to text using Google Speech-to-Text. Supports OGG, OGA, OPUS, MP3, M4A, WEBM, WAV formats. This is used automatically when the user sends voice messages.",
    parameters=[
        {"name": "audio_path", "type": "string", "description": "Path to the audio file", "required": True},
        {"name": "language", "type": "string", "description": "BCP-47 language code (e.g. 'it-IT', 'en-US')", "default": "it-IT", "required": False},
    ],
)
async def transcribe_audio(audio_path: str, language: str | None = None) -> dict:
    lang = language or settings.audio.language
    loop = asyncio.get_event_loop()

    try:
        result = await loop.run_in_executor(
            None, _transcribe_sync, audio_path, lang
        )
        if result.get("status") == "success":
            logger.info("Audio transcribed: '%s'", result["text"][:80])
        return result
    except Exception as e:
        logger.error("Transcription failed: %s", e)
        return {"text": "", "error": str(e), "status": "error"}


async def transcribe_telegram_voice(file_path: str) -> str:
    """Convenience function for Telegram handler — returns just the text."""
    result = await transcribe_audio(file_path)
    if result.get("status") == "success":
        return result["text"]
    elif result.get("status") == "unclear":
        return "[Audio non comprensibile — prova a ripetere il messaggio]"
    else:
        return f"[Errore trascrizione audio: {result.get('error', 'unknown')}]"
