"""表结构断言：三表、统一业务字段、枚举取值、无价格字段、索引与外键。"""

from __future__ import annotations

import re

import pytest
import sqlalchemy as sa

from app.enums import FacilityCode, SpaceStatus, SpaceType, enum_values
from app.models import Base

EXPECTED_TABLES = {"site_space", "site_space_facility", "site_space_gallery"}
BUSINESS_FIELDS = {
    "id",
    "org_id",
    "site_id",
    "created_at",
    "created_by",
    "updated_at",
    "deleted_at",
}
PRICE_PATTERN = re.compile(
    r"(price|amount|fee|cost|currency|charge|discount|deposit|rmb|cny)", re.IGNORECASE
)


def test_three_tables_created_by_migration(migrated_engine) -> None:
    """迁移后恰好存在三张业务表。"""
    inspector = sa.inspect(migrated_engine)
    tables = set(inspector.get_table_names())
    assert EXPECTED_TABLES.issubset(tables)
    assert "alembic_version" in tables


@pytest.mark.parametrize("table_name", sorted(EXPECTED_TABLES))
def test_business_fields_present(migrated_engine, table_name: str) -> None:
    """三表都含统一业务字段，且删除时间可空。"""
    inspector = sa.inspect(migrated_engine)
    columns = {column["name"]: column for column in inspector.get_columns(table_name)}
    assert BUSINESS_FIELDS.issubset(columns)
    assert columns["id"]["nullable"] is False
    assert columns["org_id"]["nullable"] is False
    assert columns["site_id"]["nullable"] is False
    assert columns["deleted_at"]["nullable"] is True


def test_site_space_column_types(migrated_engine) -> None:
    """面积与容量为整数列，摘要长度上限 80，正文为文本。"""
    inspector = sa.inspect(migrated_engine)
    columns = {column["name"]: column for column in inspector.get_columns("site_space")}
    assert columns["area_sqm"]["type"].python_type is int
    assert columns["capacity_min"]["type"].python_type is int
    assert columns["capacity_max"]["type"].python_type is int
    assert columns["sort_order"]["type"].python_type is int
    assert columns["summary"]["type"].length == 80
    assert columns["slug"]["type"].length == 64
    assert columns["cover_media_id"]["nullable"] is True


def test_no_price_columns_anywhere(migrated_engine) -> None:
    """官网不展示价格，三表都不允许出现价格类字段。"""
    inspector = sa.inspect(migrated_engine)
    offenders: list[str] = []
    for table_name in sorted(EXPECTED_TABLES):
        for column in inspector.get_columns(table_name):
            if PRICE_PATTERN.search(column["name"]):
                offenders.append(f"{table_name}.{column['name']}")
    assert offenders == []


def _constraint_catalog(engine: sa.Engine) -> str:
    """按方言读取真实约束定义：PG 查系统目录，SQLite 查 sqlite_master。"""
    with engine.connect() as connection:
        if engine.dialect.name == "postgresql":
            rows = connection.execute(
                sa.text(
                    "select c.conname, pg_get_constraintdef(c.oid) "
                    "from pg_constraint c "
                    "join pg_class t on t.oid = c.conrelid "
                    "join pg_namespace n on n.oid = t.relnamespace "
                    "where n.nspname = current_schema() order by c.conname"
                )
            ).all()
            return "\n".join(f"{name}: {definition}" for name, definition in rows)
        ddl = connection.execute(
            sa.text("select sql from sqlite_master where type='table'")
        ).scalars().all()
    return "\n".join(statement for statement in ddl if statement)


def test_enum_check_constraints_list_all_values(migrated_engine) -> None:
    """三组受控取值以 CHECK 落地，取值集合与枚举声明一致。"""
    joined = _constraint_catalog(migrated_engine)
    for value in enum_values(SpaceType):
        assert f"'{value}'" in joined
    for value in enum_values(FacilityCode):
        assert f"'{value}'" in joined
    for value in enum_values(SpaceStatus):
        assert f"'{value}'" in joined


def test_named_constraints_exist(migrated_engine) -> None:
    """关键约束按命名规约建出，便于后续排障与文档对应。"""
    joined = _constraint_catalog(migrated_engine)
    for name in (
        "ck_site_space_capacity_range",
        "ck_site_space_summary_length",
        "ck_site_space_area_sqm_non_negative",
        "uq_site_space_org_site_slug",
        "uq_site_space_facility_space_code",
        "uq_site_space_gallery_space_media",
    ):
        assert name in joined, name


def test_indexes_present(migrated_engine) -> None:
    """列表页与图集排序所需索引存在。"""
    inspector = sa.inspect(migrated_engine)
    space_indexes = {index["name"] for index in inspector.get_indexes("site_space")}
    gallery_indexes = {index["name"] for index in inspector.get_indexes("site_space_gallery")}
    assert "ix_site_space_listing" in space_indexes
    assert "ix_site_space_gallery_space_sort" in gallery_indexes


@pytest.mark.parametrize(
    "table_name", ["site_space_facility", "site_space_gallery"]
)
def test_child_tables_cascade_on_delete(migrated_engine, table_name: str) -> None:
    """子表外键指向主表并声明 ON DELETE CASCADE。"""
    inspector = sa.inspect(migrated_engine)
    foreign_keys = inspector.get_foreign_keys(table_name)
    assert len(foreign_keys) == 1
    assert foreign_keys[0]["referred_table"] == "site_space"
    assert foreign_keys[0]["options"].get("ondelete", "").upper() == "CASCADE"


def test_metadata_matches_expected_tables() -> None:
    """模型元数据与迁移目标一致，防止只改模型不改迁移。"""
    assert set(Base.metadata.tables) == EXPECTED_TABLES
