"""空间主表：官网空间介绍的标题区、参数与富文本正文。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.enums import SpaceStatus, SpaceType, enum_column
from app.models.base import Base, BusinessFieldsMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.site_space_facility import SiteSpaceFacility
    from app.models.site_space_gallery import SiteSpaceGallery

SUMMARY_MAX_CHARS = 80


class SiteSpace(Base, UUIDPrimaryKeyMixin, BusinessFieldsMixin):
    """会员空间的一个对外展示单元（工位区、办公室、会议室、路演厅、会客廊、播客间）。"""

    __tablename__ = "site_space"

    slug: Mapped[str] = mapped_column(sa.String(64), nullable=False)
    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    floor_label: Mapped[str] = mapped_column(sa.String(32), nullable=False)
    area_sqm: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    capacity_min: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("1")
    )
    capacity_max: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    space_type: Mapped[SpaceType] = mapped_column(
        enum_column(SpaceType, "space_type_enum"), nullable=False
    )
    summary: Mapped[str] = mapped_column(sa.String(SUMMARY_MAX_CHARS), nullable=False)
    description: Mapped[str] = mapped_column(sa.Text, nullable=False)
    cover_media_id: Mapped[uuid.UUID | None] = mapped_column(sa.Uuid(), nullable=True)
    sort_order: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    status: Mapped[SpaceStatus] = mapped_column(
        enum_column(SpaceStatus, "space_status_enum"),
        nullable=False,
        server_default=text("'draft'"),
    )

    facilities: Mapped[list["SiteSpaceFacility"]] = relationship(
        "SiteSpaceFacility",
        back_populates="space",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="SiteSpaceFacility.facility_code",
    )
    gallery: Mapped[list["SiteSpaceGallery"]] = relationship(
        "SiteSpaceGallery",
        back_populates="space",
        cascade="all, delete-orphan",
        lazy="selectin",
        order_by="(SiteSpaceGallery.sort_order, SiteSpaceGallery.id)",
    )

    __table_args__ = (
        UniqueConstraint(
            "org_id", "site_id", "slug", name="uq_site_space_org_site_slug"
        ),
        CheckConstraint("capacity_min <= capacity_max", name="capacity_range"),
        CheckConstraint("capacity_min >= 0", name="capacity_min_non_negative"),
        CheckConstraint("area_sqm >= 0", name="area_sqm_non_negative"),
        CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        CheckConstraint("length(summary) <= 80", name="summary_length"),
        Index(
            "ix_site_space_listing",
            "org_id",
            "site_id",
            "status",
            "sort_order",
        ),
    )

    @validates("summary")
    def _validate_summary(self, _key: str, value: str) -> str:
        """摘要超过 80 字直接拒绝，比等数据库报错更早、信息更清楚。"""
        cleaned = (value or "").strip()
        if len(cleaned) > SUMMARY_MAX_CHARS:
            raise ValueError(
                f"summary 最多 {SUMMARY_MAX_CHARS} 字，收到 {len(cleaned)} 字"
            )
        return cleaned

    @validates("capacity_min", "capacity_max")
    def _validate_capacity(self, key: str, value: int) -> int:
        """容量区间两端非负；区间大小关系由数据库检查约束兜底。"""
        if value is None or int(value) < 0:
            raise ValueError(f"{key} 不能为负数：{value!r}")
        return int(value)

    @validates("area_sqm", "sort_order")
    def _validate_non_negative(self, key: str, value: int) -> int:
        """面积与排序值为非负整数。"""
        if value is None or int(value) < 0:
            raise ValueError(f"{key} 不能为负数：{value!r}")
        return int(value)

    def __repr__(self) -> str:
        return f"<SiteSpace {self.slug} {self.space_type}>"
