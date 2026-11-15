"""Runtime configuration, read from environment variables (12-factor style)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Settings:
    db_path: str = field(default_factory=lambda: os.getenv("DB_PATH", "lendflow.db"))
    jwt_secret: str = field(default_factory=lambda: os.getenv("JWT_SECRET", "dev-only-change-me-0123456789abcdef"))
    jwt_ttl_minutes: int = field(default_factory=lambda: int(os.getenv("JWT_TTL_MINUTES", "15")))
    bureau_url: str = field(default_factory=lambda: os.getenv("BUREAU_URL", "http://localhost:8081"))
    bureau_api_key: str = field(default_factory=lambda: os.getenv("BUREAU_API_KEY", "dev-partner-key"))
    bureau_timeout_s: float = field(default_factory=lambda: float(os.getenv("BUREAU_TIMEOUT_S", "2.0")))
    bureau_max_attempts: int = field(default_factory=lambda: int(os.getenv("BUREAU_MAX_ATTEMPTS", "3")))
