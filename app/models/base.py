"""声明基类与统一业务字段。三张表共用同一套租户、审计与软删除字段。"""

from __future__ import annotations

import uuid
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """所有业务表的声明基类，约束命名统一由命名规约生成。"""

    metadata = sa.MetaData(naming_convention=NAMING_CONVENTION)


class UUIDPrimaryKeyMixin:
    """主键：UUIDv4，由应用侧生成，不依赖数据库扩展。"""

    id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(), primary_key=True, default=uuid.uuid4
    )


class BusinessFieldsMixin:
    """统一业务字段：租户范围、审计时间与执行人、软删除时间。"""

    org_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid(), nullable=False)
    site_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
    )
    created_by: Mapped[uuid.UUID] = mapped_column(sa.Uuid(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        sa.DateTime(timezone=True),
        nullable=False,
        server_default=sa.func.now(),
        onupdate=sa.func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime(timezone=True), nullable=True
    )

    @property
    def is_deleted(self) -> bool:
        """软删除标记；查询侧统一按 deleted_at IS NULL 过滤。"""
        return self.deleted_at is not None
