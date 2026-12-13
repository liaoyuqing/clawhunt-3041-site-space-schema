"""查询层：官网只读视角的取数入口，统一排除软删除行。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.enums import SpaceStatus
from app.models import SiteSpace, SiteSpaceFacility


def list_published_spaces(
    session: Session, *, org_id: uuid.UUID, site_id: uuid.UUID
) -> list[SiteSpace]:
    """官网列表：只要 published 且未软删除的空间，按 sort_order、名称排序。"""
    statement = (
        select(SiteSpace)
        .where(
            SiteSpace.org_id == org_id,
            SiteSpace.site_id == site_id,
            SiteSpace.status == SpaceStatus.PUBLISHED,
            SiteSpace.deleted_at.is_(None),
        )
        .order_by(SiteSpace.sort_order, SiteSpace.name)
    )
    return list(session.scalars(statement).all())


def get_space_by_slug(
    session: Session, *, org_id: uuid.UUID, site_id: uuid.UUID, slug: str
) -> SiteSpace | None:
    """详情页取数：只有已发布且未软删除的空间对外可见。"""
    statement = select(SiteSpace).where(
        SiteSpace.org_id == org_id,
        SiteSpace.site_id == site_id,
        SiteSpace.slug == slug,
        SiteSpace.status == SpaceStatus.PUBLISHED,
        SiteSpace.deleted_at.is_(None),
    )
    return session.scalars(statement).first()


def count_spaces_by_type(
    session: Session, *, org_id: uuid.UUID, site_id: uuid.UUID
) -> dict[str, int]:
    """按业态统计未删除空间数量，用于校验六种取值覆盖情况。"""
    statement = (
        select(SiteSpace.space_type, func.count(SiteSpace.id))
        .where(
            SiteSpace.org_id == org_id,
            SiteSpace.site_id == site_id,
            SiteSpace.deleted_at.is_(None),
        )
        .group_by(SiteSpace.space_type)
    )
    counts: dict[str, int] = {}
    for space_type, total in session.execute(statement):
        key = getattr(space_type, "value", space_type)
        counts[str(key)] = int(total)
    return counts


def facility_code_coverage(
    session: Session, *, org_id: uuid.UUID, site_id: uuid.UUID
) -> set[str]:
    """已用到的设施编码集合，用于核对十二项取值是否全部被种子覆盖。"""
    statement = select(SiteSpaceFacility.facility_code).where(
        SiteSpaceFacility.org_id == org_id,
        SiteSpaceFacility.site_id == site_id,
        SiteSpaceFacility.deleted_at.is_(None),
    )
    codes: set[str] = set()
    for value in session.scalars(statement):
        codes.add(str(getattr(value, "value", value)))
    return codes


def soft_delete_space(
    session: Session,
    space: SiteSpace,
    *,
    at: datetime | None = None,
) -> None:
    """软删除：只写 deleted_at，行数据与子表保留以便追溯。

    本单字段集中没有 deleted_by，删除人由平台审计日志记录，不在业务表落库。
    """
    space.deleted_at = at or datetime.now(timezone.utc)
    session.add(space)
    session.flush()