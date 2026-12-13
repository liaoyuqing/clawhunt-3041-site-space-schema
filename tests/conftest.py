"""测试夹具：每个用例独立建库，并跑真实 Alembic 迁移建表（不用元数据直建）。"""

from __future__ import annotations

import enum
import uuid
from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
import sqlalchemy as sa
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.db import create_db_engine, session_factory
from app.enums import SpaceStatus, SpaceType
from app.models import Base, SiteSpace
from app.seed import SEED_OPERATOR_ID, SEED_ORG_ID, SEED_SITE_ID

REPO_ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="session")
def alembic_config() -> Config:
    """指向仓库内 alembic.ini；连接串由每个用例注入。"""
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    return config


@pytest.fixture()
def database_url(tmp_path: Path) -> str:
    """每个用例一个独立 SQLite 文件库。"""
    return f"sqlite+pysqlite:///{(tmp_path / 'case.db').as_posix()}"


@pytest.fixture()
def migrated_engine(database_url: str, alembic_config: Config) -> Iterator[Engine]:
    """迁移到 head 后返回引擎，保证被测表结构就是迁移产物。"""
    alembic_config.set_main_option("sqlalchemy.url", database_url)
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
        for key, value in values.items():
            prepared[key] = value.value if isinstance(value, enum.Enum) else str(value) if isinstance(value, uuid.UUID) else value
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