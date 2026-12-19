"""测试夹具：每个用例独立建库（SQLite 文件或 PG 专用 schema），跑真实 Alembic 迁移建表。

显式设置 TEST_DATABASE_URL（优先）或 DATABASE_URL，且连接串为 PostgreSQL 时，
夹具在该实例上为每个用例新建随机 schema，结束后 DROP；不设置时回退到临时 SQLite 文件。
"""

from __future__ import annotations

import enum
import os
import secrets
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
import sqlalchemy as sa
from sqlalchemy import Engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.config import ENV_DATABASE_SCHEMA, alembic_url
from app.db import create_db_engine, session_factory
from app.enums import SpaceStatus, SpaceType
from app.models import Base, SiteSpace
from app.seed import SEED_OPERATOR_ID, SEED_ORG_ID, SEED_SITE_ID

REPO_ROOT = Path(__file__).resolve().parents[1]
TEST_SCHEMA_PREFIX = "r3041_t_"


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    """指向仓库内 alembic.ini；连接串由每个用例注入。"""
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    return config


def _configured_test_dsn() -> str:
    """仅 PostgreSQL 连接串启用共享实例；其他取值走独立 SQLite 临时库。"""
    for name in ("TEST_DATABASE_URL", "DATABASE_URL"):
        value = os.environ.get(name, "").strip()
        if value and make_url(value).get_backend_name() == "postgresql":
            return value
    return ""


@pytest.fixture(scope="session")
def pg_admin_engine() -> Iterator[Engine | None]:
    """管理连接不设置 search_path，只用于创建与回收每个用例的专用 schema。"""
    dsn = _configured_test_dsn()
    if not dsn:
        yield None
        return
    engine = sa.create_engine(dsn, pool_pre_ping=True)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def database_url(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, pg_admin_engine: Engine | None) -> Iterator[str]:
    """PG 下每用例独立 schema；未配置 PG 时保留每用例独立 SQLite 文件回退。"""
    dsn = _configured_test_dsn()
    if dsn and pg_admin_engine is not None:
        schema = TEST_SCHEMA_PREFIX + secrets.token_hex(5)
        with pg_admin_engine.begin() as connection:
            connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        monkeypatch.setenv(ENV_DATABASE_SCHEMA, schema)
        try:
            yield dsn
        finally:
            with pg_admin_engine.begin() as connection:
                connection.execute(sa.text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
        return
    monkeypatch.delenv(ENV_DATABASE_SCHEMA, raising=False)
    yield f"sqlite+pysqlite:///{(tmp_path / 'case.db').as_posix()}"


@pytest.fixture()
def migrated_engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    """迁移到 head 后返回引擎，保证被测表结构就是迁移产物。"""
    alembic_config.set_main_option("sqlalchemy.url", alembic_url(database_url))
    command.upgrade(alembic_config, "head")
    engine = create_db_engine(database_url)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def session(migrated_engine: Engine) -> Iterator[Session]:
    """会话：用例自行 commit，异常时回滚。"""
    factory = session_factory(migrated_engine)
    db_session = factory()
    try:
        yield db_session
    finally:
        db_session.rollback()
        db_session.close()


@pytest.fixture()
def org_id() -> uuid.UUID:
    return SEED_ORG_ID


@pytest.fixture()
def site_id() -> uuid.UUID:
    return SEED_SITE_ID


@pytest.fixture()
def make_space(session: Session):
    """构造一个合法空间，字段可按用例覆盖。"""

    def _make(**overrides: object) -> SiteSpace:
        payload: dict[str, object] = {
            "id": uuid.uuid4(),
            "org_id": SEED_ORG_ID,
            "site_id": SEED_SITE_ID,
            "created_by": SEED_OPERATOR_ID,
            "slug": f"space-{uuid.uuid4().hex[:10]}",
            "name": "测试空间",
            "floor_label": "3F",
            "area_sqm": 100,
            "capacity_min": 1,
            "capacity_max": 10,
            "space_type": SpaceType.OPEN_DESK,
            "summary": "用于用例的虚构空间摘要",
            "description": "<p>用于用例的虚构正文</p>",
            "sort_order": 10,
            "status": SpaceStatus.PUBLISHED,
        }
        payload.update(overrides)
        space = SiteSpace(**payload)
        session.add(space)
        return space

    return _make


@pytest.fixture()
def sql_insert(session: Session):
    """用 text() 直插，绕过 ORM 与类型层，验证数据库约束本身。"""

    def _insert(table_name: str, **values: object) -> None:
        prepared: dict[str, object] = {}
        is_postgresql = session.get_bind().dialect.name == "postgresql"
        for key, value in values.items():
            if isinstance(value, enum.Enum):
                prepared[key] = value.value
            elif isinstance(value, uuid.UUID):
                prepared[key] = value if is_postgresql else str(value)
            else:
                prepared[key] = value
        columns = ", ".join(prepared)
        marks = ", ".join(f":{name}" for name in prepared)
        statement = sa.text(
            f"insert into {table_name} ({columns}) values ({marks})"
        )
        session.execute(statement, prepared)

    return _insert


@pytest.fixture()
def raw_insert_space(sql_insert):
    """直插一行空间，字段可按用例覆盖。"""

    def _insert(**overrides: object) -> None:
        values: dict[str, object] = {
            "id": uuid.uuid4(),
            "org_id": SEED_ORG_ID,
            "site_id": SEED_SITE_ID,
            "created_by": SEED_OPERATOR_ID,
            "slug": f"raw-{uuid.uuid4().hex[:10]}",
            "name": "直插空间",
            "floor_label": "3F",
            "area_sqm": 60,
            "capacity_min": 1,
            "capacity_max": 6,
            "space_type": "open_desk",
            "summary": "直插用例摘要",
            "description": "<p>直插正文</p>",
            "sort_order": 10,
            "status": "published",
        }
        values.update(overrides)
        sql_insert("site_space", **values)

    return _insert