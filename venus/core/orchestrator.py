"""
Venus Agent — Core Orchestrator

The brain: receives input → builds context → decides strategy →
executes tool calls in a loop → checks for capability denial →
returns final response. Supports sub-agent delegation.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from venus.config import settings
from venus.llm.client import llm_client
from venus.llm.tool_protocol import parse_tool_calls, has_tool_calls, format_tool_result
from venus.tools.registry import registry
from venus.core.context_manager import context_manager
from venus.core.capability_aware import capability_system
from venus.core.identity import identity_engine
from venus.memory.conversation import conversation_memory
from venus.memory.fact_store import fact_store
from venus.agents.delegator import delegator

logger = logging.getLogger(__name__)

# Max iterations for tool call loop (safety break)
MAX_TOOL_ITERATIONS = 10
# Max retries for capability denial correction
MAX_DENIAL_RETRIES = 2


class Orchestrator:
    """Main orchestration engine — the agent's brain."""

    async def process_message(
        self,
        user_input: str,
        is_audio: bool = False,
        audio_transcription: str | None = None,
    ) -> str:
        """Process a user message end-to-end and return the final response.

        Flow:
        1. Build context (system prompt + history + facts)
        2. Send to LLM with tools
        3. If tool call → execute → feed result back → repeat
        4. Check for false capability denial → retry if needed
        5. Save conversation history
        6. Return final text
        """
        # Save user message to memory
        actual_text = audio_transcription if is_audio and audio_transcription else user_input
        await conversation_memory.add_message(
            role="user",
            content=actual_text,
            msg_type="audio" if is_audio else "text",
        )

        # Build messages with full context
        messages = await context_manager.build_messages(
            user_input=actual_text,
            is_audio=is_audio,
            audio_transcription=audio_transcription,
        )

        # Get all tool schemas
        tool_schemas = registry.get_ollama_schemas()

        # === Tool Call Loop ===
        response_text = ""
        for iteration in range(MAX_TOOL_ITERATIONS):
            logger.debug("Orchestrator iteration %d/%d", iteration + 1, MAX_TOOL_ITERATIONS)

            response = await llm_client.chat(
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
            )

            # Check if the model wants to call tools
            if has_tool_calls(response):
                tool_calls = parse_tool_calls(response)
                logger.info(
                    "Tool calls requested: %s",
                    [tc.name for tc in tool_calls],
                )

                # Execute tool calls (parallel if multiple)
                if len(tool_calls) == 1:
                    results = [await registry.execute(tool_calls[0])]
                else:
                    results = await registry.execute_parallel(tool_calls)

                # Add assistant's tool call message
                messages.append(response["message"])

                # Add tool results as messages
                for tc, result in zip(tool_calls, results):
                    tool_msg = format_tool_result(
                        tool_name=tc.name,
                        result=result.get("result"),
                        error=result.get("error") if result["status"] == "error" else None,
                    )
                    messages.append(tool_msg)

                # Continue loop — model will process tool results
                continue

            # No tool calls — we have a text response
            response_text = response.get("message", {}).get("content", "")
            break
        else:
            # Exceeded max iterations
            logger.warning("Orchestrator hit max iterations (%d)", MAX_TOOL_ITERATIONS)
            if not response_text:
                response_text = "Ho processato troppe operazioni in sequenza. Ecco quello che ho trovato finora — dimmi se vuoi che continui su qualcosa di specifico."

        # === Capability Denial Check ===
        response_text = await self._check_denial(messages, response_text)

        # === Post-processing ===
        # Save assistant response
        await conversation_memory.add_message(
            role="assistant",
            content=response_text,
        )

        # Track interaction for identity evolution
        await identity_engine.on_interaction(actual_text, response_text)

        # Check if we should summarize conversation
        if await conversation_memory.should_summarize():
            await self._summarize_conversation()

        return response_text

    async def _check_denial(self, messages: list[dict], response_text: str) -> str:
        """Check for false capability denials and retry if needed."""
        for attempt in range(MAX_DENIAL_RETRIES):
            correction = capability_system.check_for_false_denial(response_text)
            if correction is None:
                return response_text

            logger.info("Correcting false denial (attempt %d)", attempt + 1)

            # Re-prompt with correction
            messages.append({"role": "assistant", "content": response_text})
            messages.append({"role": "user", "content": correction})

            tool_schemas = registry.get_ollama_schemas()
            response = await llm_client.chat(
                messages=messages,
                tools=tool_schemas if tool_schemas else None,
            )

            # Handle potential tool calls from correction
            if has_tool_calls(response):
                tool_calls = parse_tool_calls(response)
                if len(tool_calls) == 1:
                    results = [await registry.execute(tool_calls[0])]
                else:
                    results = await registry.execute_parallel(tool_calls)

                messages.append(response["message"])
                for tc, result in zip(tool_calls, results):
                    tool_msg = format_tool_result(
                        tool_name=tc.name,
                        result=result.get("result"),
                        error=result.get("error") if result["status"] == "error" else None,
                    )
                    messages.append(tool_msg)

                # Get final response after tool execution
                response = await llm_client.chat(messages=messages)

            response_text = response.get("message", {}).get("content", "")

        return response_text

    async def _summarize_conversation(self) -> None:
        """Summarize older messages to keep context manageable."""
        try:
            recent = await conversation_memory.get_recent_messages()
            if len(recent) < settings.memory.summary_threshold:
                return

            # Take the older half for summarization
            to_summarize = recent[: len(recent) // 2]
            text = "\n".join(
                f"{m['role']}: {m['content']}" for m in to_summarize
            )

            summary = await llm_client.generate_summary(text)
            await conversation_memory.save_summary(summary)
            logger.info("Conversation summarized (%d messages)", len(to_summarize))
        except Exception as e:
            logger.error("Summarization failed: %s", e)

    async def process_scheduled_scan(self) -> str:
        """Run a scheduled opportunity scan and return a briefing."""
        return await self.process_message(
            "Esegui un scan completo delle opportunità in tutte le categorie. "
            "Analizza i risultati, salva quelli interessanti, e preparami un briefing "
            "con le migliori opportunità trovate."
        )


orchestrator = Orchestrator()
