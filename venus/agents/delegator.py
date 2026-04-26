"""
Venus Agent — Sub-Agent Delegator

Spawns lightweight sub-agents for parallel task execution.
Each sub-agent has a focused scope, limited tools, and no conversation history.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any

from venus.config import settings
from venus.llm.client import llm_client
from venus.llm.tool_protocol import parse_tool_calls, has_tool_calls, format_tool_result
from venus.tools.registry import registry

logger = logging.getLogger(__name__)

MAX_SUB_AGENT_ITERATIONS = 5


@dataclass
class SubAgentTask:
    """A task to be delegated to a sub-agent."""
    description: str
    tools: list[str]  # Tool names this sub-agent can use
    context: str = ""  # Additional context
    timeout: float = 60.0


@dataclass
class SubAgentResult:
    """Result from a sub-agent execution."""
    task: str
    status: str  # "success", "error", "timeout"
    result: str
    tools_used: list[str]
    duration_ms: float = 0


class SubAgent:
    """A lightweight, single-purpose agent for delegated tasks."""

    def __init__(self, task: SubAgentTask) -> None:
        self.task = task

    async def execute(self) -> SubAgentResult:
        """Execute the sub-agent's task."""
        import time
        start = time.monotonic()
        tools_used: list[str] = []

        # Build focused system prompt
        system_prompt = (
            "You are a focused sub-agent. Complete the following task efficiently.\n"
            "Use the available tools as needed. Be concise in your response.\n"
            "Return only the relevant results, no small talk.\n"
            "Respond in Italian when generating the final output."
        )
        if self.task.context:
            system_prompt += f"\n\nContext: {self.task.context}"

        messages: list[dict] = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": self.task.description},
        ]

        # Get schemas only for allowed tools
        tool_schemas = registry.get_ollama_schemas(self.task.tools)

        try:
            for iteration in range(MAX_SUB_AGENT_ITERATIONS):
                response = await llm_client.chat(
                    messages=messages,
                    tools=tool_schemas if tool_schemas else None,
                    model=settings.llm.sub_agent_model,
                    temperature=settings.llm.sub_agent_temperature,
                )

                if has_tool_calls(response):
                    tool_calls = parse_tool_calls(response)
                    tools_used.extend(tc.name for tc in tool_calls)

                    # Execute tools
                    if len(tool_calls) == 1:
                        results = [await registry.execute(tool_calls[0], timeout=self.task.timeout)]
                    else:
                        results = await registry.execute_parallel(tool_calls, timeout=self.task.timeout)

                    messages.append(response["message"])
                    for tc, result in zip(tool_calls, results):
                        tool_msg = format_tool_result(
                            tc.name,
                            result.get("result"),
                            result.get("error") if result["status"] == "error" else None,
                        )
                        messages.append(tool_msg)
                    continue

                # Got text response
                elapsed = (time.monotonic() - start) * 1000
                return SubAgentResult(
                    task=self.task.description,
                    status="success",
                    result=response.get("message", {}).get("content", ""),
                    tools_used=tools_used,
                    duration_ms=elapsed,
                )

            # Max iterations reached
            elapsed = (time.monotonic() - start) * 1000
            return SubAgentResult(
                task=self.task.description,
                status="error",
                result="Sub-agent exceeded maximum iterations",
                tools_used=tools_used,
                duration_ms=elapsed,
            )

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start) * 1000
            return SubAgentResult(
                task=self.task.description,
                status="timeout",
                result="Sub-agent timed out",
                tools_used=tools_used,
                duration_ms=elapsed,
            )
        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            logger.error("Sub-agent failed: %s", e, exc_info=True)
            return SubAgentResult(
                task=self.task.description,
                status="error",
                result=str(e),
                tools_used=tools_used,
                duration_ms=elapsed,
            )


class Delegator:
    """Manages sub-agent creation and parallel execution."""

    async def delegate(self, tasks: list[SubAgentTask]) -> list[SubAgentResult]:
        """Execute multiple sub-agent tasks in parallel."""
        logger.info("Delegating %d tasks to sub-agents", len(tasks))

        agents = [SubAgent(task) for task in tasks]

        # Run all sub-agents concurrently
        results = await asyncio.gather(
            *(agent.execute() for agent in agents),
            return_exceptions=True,
        )

        # Handle exceptions
        processed: list[SubAgentResult] = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                processed.append(SubAgentResult(
                    task=tasks[i].description,
                    status="error",
                    result=str(result),
                    tools_used=[],
                ))
            else:
                processed.append(result)

        # Log summary
        success = sum(1 for r in processed if r.status == "success")
        logger.info(
            "Delegation complete: %d/%d succeeded (total: %.0fms)",
            success, len(processed),
            sum(r.duration_ms for r in processed),
        )

        return processed

    async def delegate_single(self, task: SubAgentTask) -> SubAgentResult:
        """Execute a single sub-agent task."""
        results = await self.delegate([task])
        return results[0]

    def merge_results(self, results: list[SubAgentResult]) -> str:
        """Merge sub-agent results into a unified text."""
        parts: list[str] = []
        for r in results:
            if r.status == "success":
                parts.append(f"[Task: {r.task[:60]}]\n{r.result}")
            else:
                parts.append(f"[Task: {r.task[:60]}] — Failed: {r.result}")

        return "\n\n---\n\n".join(parts)


delegator = Delegator()
