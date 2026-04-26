"""
Venus Agent — Tool Registry

Central registry with decorator-based auto-registration.
Handles discovery, schema generation, execution, and timeout management.
"""

from __future__ import annotations

import asyncio
import inspect
import logging
import time
from typing import Any, Callable, Awaitable

from venus.llm.tool_protocol import ToolDefinition, ToolParameter, ToolCall

logger = logging.getLogger(__name__)


class ToolRegistry:
    """Central tool registry — singleton, decorator-based registration."""

    _instance: ToolRegistry | None = None

    def __new__(cls) -> ToolRegistry:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._tools: dict[str, ToolDefinition] = {}
        return cls._instance

    def register(
        self,
        name: str,
        description: str,
        parameters: list[dict] | None = None,
    ) -> Callable:
        """Decorator to register an async function as a tool.

        Usage:
            @registry.register(
                name="web_search",
                description="Search the web",
                parameters=[
                    {"name": "query", "type": "string", "description": "Search query", "required": True},
                ]
            )
            async def web_search(query: str) -> dict:
                ...
        """
        def decorator(func: Callable[..., Awaitable]) -> Callable[..., Awaitable]:
            params = []
            if parameters:
                for p in parameters:
                    params.append(ToolParameter(
                        name=p["name"],
                        type=p.get("type", "string"),
                        description=p.get("description", ""),
                        required=p.get("required", True),
                        default=p.get("default"),
                        enum=p.get("enum"),
                    ))

            tool_def = ToolDefinition(
                name=name,
                description=description,
                parameters=params,
                handler=func,
            )
            self._tools[name] = tool_def
            logger.debug("Tool registered: %s", name)
            return func

        return decorator

    def get_tool(self, name: str) -> ToolDefinition | None:
        return self._tools.get(name)

    def get_all_tools(self) -> list[ToolDefinition]:
        return list(self._tools.values())

    def get_tool_names(self) -> list[str]:
        return list(self._tools.keys())

    def get_ollama_schemas(self, tool_names: list[str] | None = None) -> list[dict]:
        """Get Ollama-format tool schemas for the specified tools (or all)."""
        tools = self._tools.values()
        if tool_names:
            tools = [t for t in tools if t.name in tool_names]
        return [t.to_ollama_schema() for t in tools]

    async def execute(self, call: ToolCall, timeout: float = 60.0) -> dict:
        """Execute a tool call with timeout and error handling.

        Returns: {"status": "success"|"error", "result": ..., "duration_ms": ...}
        """
        tool = self.get_tool(call.name)
        if not tool or not tool.handler:
            return {
                "status": "error",
                "error": f"Tool '{call.name}' not found",
                "result": None,
                "duration_ms": 0,
            }

        start = time.monotonic()
        try:
            # Validate and filter arguments to match function signature
            sig = inspect.signature(tool.handler)
            valid_args = {}
            for param_name, param in sig.parameters.items():
                if param_name in call.arguments:
                    valid_args[param_name] = call.arguments[param_name]
                elif param.default is not inspect.Parameter.empty:
                    pass  # Use default
                else:
                    return {
                        "status": "error",
                        "error": f"Missing required parameter: {param_name}",
                        "result": None,
                        "duration_ms": 0,
                    }

            result = await asyncio.wait_for(
                tool.handler(**valid_args),
                timeout=timeout,
            )
            elapsed = (time.monotonic() - start) * 1000

            logger.info(
                "Tool '%s' executed in %.0fms", call.name, elapsed
            )
            return {
                "status": "success",
                "result": result,
                "duration_ms": elapsed,
            }

        except asyncio.TimeoutError:
            elapsed = (time.monotonic() - start) * 1000
            logger.error("Tool '%s' timed out after %.0fms", call.name, elapsed)
            return {
                "status": "error",
                "error": f"Tool execution timed out after {timeout}s",
                "result": None,
                "duration_ms": elapsed,
            }
        except Exception as e:
            elapsed = (time.monotonic() - start) * 1000
            logger.error("Tool '%s' failed: %s", call.name, e, exc_info=True)
            return {
                "status": "error",
                "error": str(e),
                "result": None,
                "duration_ms": elapsed,
            }

    async def execute_parallel(
        self, calls: list[ToolCall], timeout: float = 60.0
    ) -> list[dict]:
        """Execute multiple tool calls in parallel."""
        tasks = [self.execute(call, timeout) for call in calls]
        return await asyncio.gather(*tasks)

    def get_capability_manifest(self) -> str:
        """Generate a human-readable capability manifest for the LLM."""
        lines = ["[Your Available Tools & Capabilities]"]
        for tool in self._tools.values():
            params = ", ".join(
                f"{p.name}: {p.type}" for p in tool.parameters
            )
            lines.append(f"• {tool.name}({params}) — {tool.description}")
        return "\n".join(lines)


# Global registry
registry = ToolRegistry()
