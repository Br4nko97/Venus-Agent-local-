"""
Venus Agent — Centralized Configuration

Loads all settings from .env and exposes them as typed attributes.
Single source of truth for the entire application.
"""

from __future__ import annotations

import os
import logging
from pathlib import Path
from dataclasses import dataclass, field
from dotenv import load_dotenv

# Load .env from project root
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
load_dotenv(_PROJECT_ROOT / ".env")


def _get(key: str, default: str = "") -> str:
    return os.getenv(key, default)


def _get_int(key: str, default: int = 0) -> int:
    try:
        return int(os.getenv(key, str(default)))
    except (ValueError, TypeError):
        return default


def _get_float(key: str, default: float = 0.0) -> float:
    try:
        return float(os.getenv(key, str(default)))
    except (ValueError, TypeError):
        return default


def _get_bool(key: str, default: bool = False) -> bool:
    val = os.getenv(key, str(default)).lower()
    return val in ("true", "1", "yes")


def _get_list(key: str, default: str = "") -> list[str]:
    raw = os.getenv(key, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


@dataclass(frozen=True)
class LLMConfig:
    base_url: str = _get("OLLAMA_BASE_URL", "http://localhost:11434")
    model: str = _get("OLLAMA_MODEL", "minimax-m2:cloud")
    temperature: float = _get_float("OLLAMA_TEMPERATURE", 0.7)
    context_length: int = _get_int("OLLAMA_CONTEXT_LENGTH", 32768)
    timeout: int = _get_int("OLLAMA_TIMEOUT", 120)
    sub_agent_model: str = _get("OLLAMA_SUB_AGENT_MODEL", "minimax-m2:cloud")
    sub_agent_temperature: float = _get_float("OLLAMA_SUB_AGENT_TEMPERATURE", 0.3)


@dataclass(frozen=True)
class TelegramConfig:
    bot_token: str = _get("TELEGRAM_BOT_TOKEN", "")
    allowed_users: list[int] = field(default_factory=lambda: [
        int(uid) for uid in _get_list("TELEGRAM_ALLOWED_USERS") if uid.isdigit()
    ])


@dataclass(frozen=True)
class AgentConfig:
    name: str = _get("AGENT_NAME", "Venus")
    language: str = _get("AGENT_LANGUAGE", "it")
    thinking_language: str = _get("AGENT_THINKING_LANGUAGE", "en")
    system_prompt: str = _get(
        "AGENT_SYSTEM_PROMPT",
        "Sei Venus, il braccio destro digitale per il business."
    )


@dataclass(frozen=True)
class AudioConfig:
    language: str = _get("AUDIO_LANGUAGE", "it-IT")
    provider: str = _get("AUDIO_PROVIDER", "google")


@dataclass(frozen=True)
class SearchConfig:
    max_results: int = _get_int("SEARCH_MAX_RESULTS", 10)
    region: str = _get("SEARCH_REGION", "wt-wt")
    scraper_timeout: int = _get_int("SCRAPER_TIMEOUT", 15)
    scraper_max_content: int = _get_int("SCRAPER_MAX_CONTENT_LENGTH", 15000)


@dataclass(frozen=True)
class SchedulerConfig:
    enabled: bool = _get_bool("SCHEDULER_ENABLED", True)
    scan_interval_hours: int = _get_int("SCAN_INTERVAL_HOURS", 6)
    daily_briefing_hour: int = _get_int("DAILY_BRIEFING_HOUR", 9)


@dataclass(frozen=True)
class MemoryConfig:
    db_path: str = _get("DB_PATH", "data/venus.db")
    max_conversation_history: int = _get_int("MAX_CONVERSATION_HISTORY", 50)
    summary_threshold: int = _get_int("SUMMARY_THRESHOLD", 20)
    fact_verification: bool = _get_bool("FACT_VERIFICATION_ENABLED", True)
    fact_staleness_hours: int = _get_int("FACT_STALENESS_HOURS", 24)

    @property
    def db_full_path(self) -> Path:
        return _PROJECT_ROOT / self.db_path


@dataclass(frozen=True)
class FileSystemConfig:
    allowed_directories: list[str] = field(
        default_factory=lambda: _get_list("ALLOWED_DIRECTORIES", "./data,./exports")
    )
    max_file_size_mb: int = _get_int("MAX_FILE_SIZE_MB", 10)

    @property
    def resolved_dirs(self) -> list[Path]:
        return [(_PROJECT_ROOT / d).resolve() for d in self.allowed_directories]


@dataclass(frozen=True)
class LogConfig:
    level: str = _get("LOG_LEVEL", "INFO")
    log_file: str = _get("LOG_FILE", "data/venus.log")

    @property
    def log_full_path(self) -> Path:
        return _PROJECT_ROOT / self.log_file


class Settings:
    """Singleton container for all configuration."""

    _instance: Settings | None = None

    def __new__(cls) -> Settings:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._init_settings()
        return cls._instance

    def _init_settings(self) -> None:
        self.llm = LLMConfig()
        self.telegram = TelegramConfig()
        self.agent = AgentConfig()
        self.audio = AudioConfig()
        self.search = SearchConfig()
        self.scheduler = SchedulerConfig()
        self.memory = MemoryConfig()
        self.file_system = FileSystemConfig()
        self.log = LogConfig()
        self.project_root = _PROJECT_ROOT

    def setup_logging(self) -> None:
        log_path = self.log.log_full_path
        log_path.parent.mkdir(parents=True, exist_ok=True)

        logging.basicConfig(
            level=getattr(logging, self.log.level.upper(), logging.INFO),
            format="%(asctime)s | %(name)-25s | %(levelname)-7s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            handlers=[
                logging.FileHandler(log_path, encoding="utf-8"),
                logging.StreamHandler(),
            ],
        )


# Global accessor
settings = Settings()
