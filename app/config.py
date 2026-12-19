"""运行配置。连接串与口令只从环境变量读取，仓库内不落任何凭据。"""

from __future__ import annotations

import os
import re
from pathlib import Path

import sqlalchemy as sa

DEFAULT_SQLITE_DSN = "sqlite+pysqlite:///./var/site_space.db"
ENV_DATABASE_URL = "DATABASE_URL"
ENV_DATABASE_SCHEMA = "SITE_SPACE_PG_SCHEMA"
ENV_SQL_ECHO = "SITE_SPACE_SQL_ECHO"
_SCHEMA_PATTERN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]{0,62}$")


def database_url(default: str | None = None) -> str:
    """返回当前环境的数据库连接串；未配置时回落到本地 SQLite 文件。"""
    value = os.environ.get(ENV_DATABASE_URL, "").strip()
    if value:
        return value
    if default is not None:
        return default
    return DEFAULT_SQLITE_DSN


def database_schema() -> str:
    """PostgreSQL 可选 schema；由部署或测试环境注入，避免误碰同库其他对象。"""
    value = os.environ.get(ENV_DATABASE_SCHEMA, "").strip()
    if value and not _SCHEMA_PATTERN.match(value):
        raise ValueError(f"{ENV_DATABASE_SCHEMA} 不是合法 SQL 标识符：{value!r}")
    return value


def alembic_url(url: str) -> str:
    """ConfigParser 会把 % 当插值符，写入 Alembic Config 前需要转义。"""
    return url.replace("%", "%%")


def sql_echo() -> bool:
    """是否回显 SQL，便于本地排查；生产环境保持关闭。"""
    return os.environ.get(ENV_SQL_ECHO, "").strip().lower() in {"1", "true", "yes", "on"}


def ensure_sqlite_directory(url: str) -> None:
    """SQLite 文件型连接串先建目录，避免首次建库失败。"""
    parsed = sa.engine.make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return
    database = parsed.database or ""
    if not database or database == ":memory:":
        return
    Path(database).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
