"""引擎与会话工厂。默认 SQLite 便于本机复跑，PostgreSQL 由 DATABASE_URL 注入。"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import sqlalchemy as sa
from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import database_schema, database_url, ensure_sqlite_directory


def create_db_engine(url: str | None = None, echo: bool = False) -> Engine:
    """创建引擎；SQLite 打开外键，PostgreSQL 可按环境变量限定专用 schema。"""
    resolved = url or database_url()
    ensure_sqlite_directory(resolved)
    parsed = sa.engine.make_url(resolved)
    kwargs: dict[str, object] = {"echo": echo, "pool_pre_ping": True}
    if parsed.get_backend_name() == "sqlite":
        kwargs["connect_args"] = {"check_same_thread": False}
    elif parsed.get_backend_name() == "postgresql":
        schema = database_schema()
        if schema:
            kwargs["connect_args"] = {"options": f"-csearch_path={schema}"}
    engine = create_engine(resolved, **kwargs)
    if parsed.get_backend_name() == "sqlite":
        event.listen(engine, "connect", _enable_sqlite_foreign_keys)
    return engine


def _enable_sqlite_foreign_keys(dbapi_connection: object, _record: object) -> None:
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute("PRAGMA foreign_keys=ON")
    finally:
        cursor.close()


def session_factory(engine: Engine) -> sessionmaker[Session]:
    """会话工厂：提交后仍可读属性，便于接口层序列化。"""
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


@contextmanager
def session_scope(factory: sessionmaker[Session]) -> Iterator[Session]:
    """事务边界：正常提交，异常回滚后原样抛出。"""
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
