"""
Venus Agent — Capability Awareness System

Ensures the agent is always aware of its capabilities.
Intercepts "I can't do X" responses when X is actually available.
"""

from __future__ import annotations

import logging
import re

from venus.tools.registry import registry
from venus.config import settings

logger = logging.getLogger(__name__)

# Patterns that indicate the model is denying a capability it has
_DENIAL_PATTERNS = [
    # Audio-related denials
    (r"non posso (ascoltare|sentire|processare|riprodurre)", "transcribe_audio"),
    (r"non sono in grado di (ascoltare|sentire|processare)", "transcribe_audio"),
    (r"non ho la capacit[àa] di (ascoltare|sentire)", "transcribe_audio"),
    (r"(cannot|can.?t|unable to) (listen|hear|process).*(audio|voice)", "transcribe_audio"),
    # Web search denials
    (r"non posso (cercare|navigare|accedere|fare ricerch)", "web_search"),
    (r"non ho accesso a[l]? (internet|web)", "web_search"),
    (r"(cannot|can.?t) (search|browse|access).*(web|internet)", "web_search"),
    (r"non ho (informazioni|dati) (aggiornati|recenti|attuali)", "news_search"),
    (r"(don.?t|do not) have (current|recent|updated) (information|data)", "news_search"),
    # File system denials
    (r"non posso (leggere|scrivere|accedere).*(file|document)", "read_file"),
    (r"(cannot|can.?t) (read|write|access) files", "read_file"),
    # Scraping denials
    (r"non posso (aprire|leggere|visitare).*(pagin|siti|url|link)", "scrape_webpage"),
    (r"(cannot|can.?t) (open|visit|scrape|read).*(page|website|url)", "scrape_webpage"),
]


class CapabilityAwareness:
    """Ensures the model never denies a capability it actually has."""

    def get_capability_prompt(self) -> str:
        """Generate the capability awareness section for the system prompt."""
        manifest = registry.get_capability_manifest()

        return (
            f"\n\n{manifest}\n\n"
            "[CRITICAL SELF-AWARENESS RULES]\n"
            "• You HAVE all the tools listed above. NEVER say you can't do something that a tool covers.\n"
            "• You CAN listen to/understand audio messages — they are automatically transcribed for you.\n"
            "• You CAN search the web in real-time using web_search and news_search.\n"
            "• You CAN read web pages using scrape_webpage.\n"
            "• You CAN read and write files using read_file, write_file, etc.\n"
            "• You CAN scan for business opportunities using scan_opportunities.\n"
            "• You CAN analyze trends using analyze_trends.\n"
            "• You CAN track opportunities using save_opportunity, list_opportunities, etc.\n"
            "• When a user sends audio, you receive the transcription — you DID hear them.\n"
            "• When you need current info, USE web_search — don't say your data is outdated.\n"
            "• If unsure whether you can do something, CHECK your tool list before answering.\n"
        )

    def check_for_false_denial(self, response_text: str) -> str | None:
        """Check if the model's response falsely denies a capability.

        Returns a correction prompt if a denial is detected, None otherwise.
        """
        text_lower = response_text.lower()

        for pattern, tool_name in _DENIAL_PATTERNS:
            if re.search(pattern, text_lower):
                tool = registry.get_tool(tool_name)
                if tool:
                    logger.warning(
                        "False capability denial detected! Pattern: '%s', Tool: '%s'",
                        pattern, tool_name,
                    )
                    return (
                        f"CORRECTION: You just said you can't do something, but you actually CAN. "
                        f"You have the tool '{tool.name}': {tool.description}. "
                        f"Please answer the user's question again, this time using the tool. "
                        f"Rispondi in italiano."
                    )
        return None

    def get_audio_context(self, transcription: str) -> str:
        """Generate context for audio messages so the model knows it 'heard' the user."""
        return (
            f"[The user sent a voice message. It has been automatically transcribed for you. "
            f"You successfully heard and understood the audio. Respond naturally as if you heard them speak.]\n"
            f"User's voice message: \"{transcription}\""
        )


capability_system = CapabilityAwareness()
