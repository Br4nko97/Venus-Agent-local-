"""
Venus Agent — File System Tools

Async file operations with sandboxing for security.
"""

from __future__ import annotations

import glob
import logging
from pathlib import Path

import aiofiles

from venus.config import settings
from venus.tools.registry import registry

logger = logging.getLogger(__name__)


def _is_path_allowed(path: Path) -> bool:
    """Check if a path falls within allowed directories."""
    resolved = path.resolve()
    for allowed_dir in settings.file_system.resolved_dirs:
        try:
            resolved.relative_to(allowed_dir)
            return True
        except ValueError:
            continue
    return False


def _ensure_allowed(path_str: str) -> Path:
    """Resolve path and verify it's within allowed directories."""
    path = (settings.project_root / path_str).resolve()
    if not _is_path_allowed(path):
        raise PermissionError(
            f"Access denied: '{path}' is outside allowed directories. "
            f"Allowed: {[str(d) for d in settings.file_system.resolved_dirs]}"
        )
    return path


@registry.register(
    name="read_file",
    description="Read the contents of a text file. The file must be within allowed directories.",
    parameters=[
        {"name": "path", "type": "string", "description": "Relative path to the file", "required": True},
        {"name": "max_lines", "type": "integer", "description": "Maximum number of lines to read (0 = all)", "default": 0, "required": False},
    ],
)
async def read_file(path: str, max_lines: int = 0) -> dict:
    try:
        file_path = _ensure_allowed(path)
        if not file_path.is_file():
            return {"error": f"File not found: {path}"}

        size_mb = file_path.stat().st_size / (1024 * 1024)
        if size_mb > settings.file_system.max_file_size_mb:
            return {"error": f"File too large: {size_mb:.1f}MB (max {settings.file_system.max_file_size_mb}MB)"}

        async with aiofiles.open(file_path, mode="r", encoding="utf-8", errors="replace") as f:
            if max_lines > 0:
                lines = []
                async for line in f:
                    lines.append(line)
                    if len(lines) >= max_lines:
                        break
                content = "".join(lines)
            else:
                content = await f.read()

        return {"content": content, "path": str(file_path), "size_bytes": file_path.stat().st_size}
    except PermissionError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"Failed to read file: {e}"}


@registry.register(
    name="write_file",
    description="Write content to a file. Creates parent directories if needed. The file must be within allowed directories.",
    parameters=[
        {"name": "path", "type": "string", "description": "Relative path to the file", "required": True},
        {"name": "content", "type": "string", "description": "Content to write", "required": True},
        {"name": "append", "type": "boolean", "description": "Append instead of overwrite", "default": False, "required": False},
    ],
)
async def write_file(path: str, content: str, append: bool = False) -> dict:
    try:
        file_path = _ensure_allowed(path)
        file_path.parent.mkdir(parents=True, exist_ok=True)

        mode = "a" if append else "w"
        async with aiofiles.open(file_path, mode=mode, encoding="utf-8") as f:
            await f.write(content)

        return {"status": "success", "path": str(file_path), "bytes_written": len(content.encode("utf-8"))}
    except PermissionError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"Failed to write file: {e}"}


@registry.register(
    name="list_directory",
    description="List files and directories in a given path. The path must be within allowed directories.",
    parameters=[
        {"name": "path", "type": "string", "description": "Relative path to the directory", "required": True},
        {"name": "pattern", "type": "string", "description": "Glob pattern to filter (e.g. '*.txt')", "default": "*", "required": False},
    ],
)
async def list_directory(path: str, pattern: str = "*") -> dict:
    try:
        dir_path = _ensure_allowed(path)
        if not dir_path.is_dir():
            return {"error": f"Not a directory: {path}"}

        entries = []
        for item in sorted(dir_path.glob(pattern)):
            entry = {
                "name": item.name,
                "type": "dir" if item.is_dir() else "file",
                "path": str(item.relative_to(settings.project_root)),
            }
            if item.is_file():
                entry["size_bytes"] = item.stat().st_size
            entries.append(entry)

        return {"entries": entries, "count": len(entries)}
    except PermissionError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"Failed to list directory: {e}"}


@registry.register(
    name="search_files",
    description="Search for files matching a pattern recursively within allowed directories.",
    parameters=[
        {"name": "pattern", "type": "string", "description": "Glob pattern (e.g. '**/*.py', '**/*report*')", "required": True},
        {"name": "path", "type": "string", "description": "Starting directory (relative)", "default": "data", "required": False},
    ],
)
async def search_files(pattern: str, path: str = "data") -> dict:
    try:
        dir_path = _ensure_allowed(path)
        if not dir_path.is_dir():
            return {"error": f"Not a directory: {path}"}

        matches = []
        for item in dir_path.rglob(pattern):
            if item.is_file() and _is_path_allowed(item):
                matches.append({
                    "name": item.name,
                    "path": str(item.relative_to(settings.project_root)),
                    "size_bytes": item.stat().st_size,
                })
            if len(matches) >= 50:  # Safety limit
                break

        return {"matches": matches, "count": len(matches)}
    except PermissionError as e:
        return {"error": str(e)}
    except Exception as e:
        return {"error": f"Failed to search files: {e}"}
