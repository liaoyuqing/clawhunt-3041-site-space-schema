"""Alembic 运行环境：连接串只来自环境变量，离线模式用于导出目标库 DDL。"""

from __future__ import annotations

from logging.config import fileConfig

from alembic import context

from app.config import database_url
from app.db import create_db_engine
from app.models import Base

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def _database_url() -> str:
    """优先取 alembic.ini 的 sqlalchemy.url（测试会程序化注入），否则取环境变量。"""
    configured = (config.get_main_option("sqlalchemy.url") or "").strip()
    if configured:
        return configured
    return database_url()


def run_migrations_offline() -> None:
    """离线模式：只渲染 SQL，不建立连接，用于导出 PostgreSQL 目标库 DDL。"""
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    """在线模式：SQLite 用 batch 模式渲染，PostgreSQL 直连执行。"""
    engine = create_db_engine(_database_url())
    try:
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,
                render_as_batch=connection.dialect.name == "sqlite",
            )
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
