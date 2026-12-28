"""Settings read from environment variables (and from a local .env file, never committed)."""

from __future__ import annotations

import os

from dotenv import load_dotenv
from psycopg.conninfo import make_conninfo


class ConfigError(RuntimeError):
    """Raised when required settings are missing."""


def database_dsn() -> str:
    """Connection string for Postgres.

    DATABASE_URL wins if set (used in CI); otherwise the POSTGRES_* variables from .env are used.
    """
    load_dotenv()
    if url := os.getenv("DATABASE_URL"):
        return url
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise ConfigError("POSTGRES_PASSWORD is not set. Copy .env.example to .env and fill it in.")
    return make_conninfo(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=os.getenv("POSTGRES_PORT", "5433"),
        user=os.getenv("POSTGRES_USER", "focus"),
        password=password,
        dbname=os.getenv("POSTGRES_DB", "focus"),
    )
