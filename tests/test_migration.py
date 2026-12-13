"""迁移用例：upgrade、downgrade、再 upgrade 往返，以及模型与迁移的一致性。"""

from __future__ import annotations

from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db import create_db_engine
from app.models import Base

REVISION = "2b7f1c9d4e03"
EXPECTED_TABLES = {"site_space", "site_space_facility", "site_space_gallery"}


def _tables(database_url: str) -> set[str]:
    engine = create_db_engine(database_url)
    try:
        return set(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_upgrade_downgrade_upgrade_roundtrip(database_url, alembic_config) -> None:
    """一次完整往返：建表、清空、再建表，两次结果一致。"""
    alembic_config.set_main_option("sqlalchemy.url", database_url)

    command.upgrade(alembic_config, "head")
    assert _tables(database_url) == EXPECTED_TABLES | {"alembic_version"}

    command.downgrade(alembic_config, "base")
    assert _tables(database_url) == {"alembic_version"}

    command.upgrade(alembic_config, "head")
    assert _tables(database_url) == EXPECTED_TABLES | {"alembic_version"}

    engine = create_db_engine(database_url)
    try:
        with engine.connect() as connection:
            current = connection.execute(
                sa.text("select version_num from alembic_version")
            ).scalar_one()
    finally:
        engine.dispose()
    assert current == REVISION


def test_downgrade_removes_all_business_objects(database_url, alembic_config) -> None:
    """回退后三表与索引都不残留，可干净重建。"""
    alembic_config.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    engine = create_db_engine(database_url)
    try:
        with engine.connect() as connection:
            leftovers = connection.execute(
                sa.text(
                    "select name from sqlite_master where type in ('table','index') "
                    "and name not like 'sqlite_%'"
                )
            ).scalars().all()
    finally:
        engine.dispose()
    assert [name for name in leftovers if name != "alembic_version"] == []


def test_models_and_migration_are_in_sync(migrated_engine) -> None:
    """对已迁移库做自动比对，模型与迁移之间没有待生成的差异。"""
    with migrated_engine.connect() as connection:
        context = MigrationContext.configure(connection)
        diff = compare_metadata(context, Base.metadata)
    assert diff == []


def test_postgres_ddl_uses_uuid_and_check_constraints() -> None:
    """按 PostgreSQL 方言编译建表语句，UUID 与 CHECK 约束都在。"""
    dialect = postgresql.dialect()
    for table in Base.metadata.sorted_tables:
        ddl = str(CreateTable(table).compile(dialect=dialect))
        assert "CREATE TABLE" in ddl
        assert "price" not in ddl.lower()
    space_ddl = str(
        CreateTable(Base.metadata.tables["site_space"]).compile(dialect=dialect)
    )
    assert "UUID" in space_ddl.upper()
    assert "CHECK (capacity_min <= capacity_max)" in space_ddl
    assert "CHECK (length(summary) <= 80)" in space_ddl
    assert "VARCHAR(80)" in space_ddl
