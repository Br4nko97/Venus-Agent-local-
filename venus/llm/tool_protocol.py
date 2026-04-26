"""
Venus Agent — Tool Protocol

Defines how tools are declared, serialized to Ollama JSON schema,
and how tool call responses are parsed and validated.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class ToolParameter:
    name: str
    type: str  # "string", "integer", "number", "boolean", "array"
    description: str
    required: bool = True
    default: Any = None
    enum: list[str] | None = None


@dataclass
class ToolDefinition:
    name: str
    description: str
    parameters: list[ToolParameter] = field(default_factory=list)
    handler: Any = None  # async callable

    def to_ollama_schema(self) -> dict:
        """Convert to Ollama-native tool schema (OpenAI-compatible)."""
        properties = {}
        required = []

        for param in self.parameters:
            prop: dict[str, Any] = {
                "type": param.type,
                "description": param.description,
            }
            if param.enum:
                prop["enum"] = param.enum
            if param.default is not None:
                prop["default"] = param.default

            properties[param.name] = prop
            if param.required:
                required.append(param.name)

        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": {
                    "type": "object",
                    "properties": properties,
                    "required": required,
                },
            },
        }


@dataclass
class ToolCall:
    """Parsed tool call from the model's response."""
    name: str
    arguments: dict[str, Any]
    raw: dict | None = None


def parse_tool_calls(response: dict) -> list[ToolCall]:
    """Extract tool calls from an Ollama chat response.

    Ollama returns tool_calls in message when the model decides to use tools.
    """
    message = response.get("message", {})
    raw_calls = message.get("tool_calls", [])

    if not raw_calls:
        return []

    calls: list[ToolCall] = []
    for raw in raw_calls:
        try:
            func = raw.get("function", {})
            name = func.get("name", "")
            args = func.get("arguments", {})

            # Arguments might be a string (JSON) or already a dict
            if isinstance(args, str):
                args = json.loads(args)

            calls.append(ToolCall(name=name, arguments=args, raw=raw))
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            logger.warning("Failed to parse tool call: %s — raw: %s", e, raw)
            continue

    return calls


def has_tool_calls(response: dict) -> bool:
    """Quick check if a response contains tool calls."""
    return bool(response.get("message", {}).get("tool_calls"))


def format_tool_result(tool_name: str, result: Any, error: str | None = None) -> dict:
    """Format a tool execution result as a message for the conversation."""
    if error:
        content = json.dumps({
            "tool": tool_name,
            "status": "error",
            "error": error,
        }, ensure_ascii=False)
    else:
        # Ensure result is JSON-serializable
        if isinstance(result, str):
            content = result
        else:
            try:
                content = json.dumps(result, ensure_ascii=False, default=str)
            except (TypeError, ValueError):
                content = str(result)

    return {
        "role": "tool",
        "content": content,
    }
