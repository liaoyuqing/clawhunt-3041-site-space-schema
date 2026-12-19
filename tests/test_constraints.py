"""约束用例：容量区间、摘要长度、枚举取值、唯一性与级联删除。"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import delete, func, select
from sqlalchemy.exc import DataError, IntegrityError

from app.enums import FacilityCode, SpaceStatus, SpaceType
from app.models import SiteSpace, SiteSpaceFacility, SiteSpaceGallery
from app.repositories import list_published_spaces, soft_delete_space
from app.seed import SEED_OPERATOR_ID, SEED_ORG_ID, SEED_SITE_ID


def test_capacity_min_greater_than_max_rejected(session, make_space) -> None:
    """capacity_min 大于 capacity_max 时数据库检查约束拒绝写入。"""
    make_space(capacity_min=12, capacity_max=8)
    with pytest.raises(IntegrityError) as error:
        session.flush()
    assert "capacity_range" in str(error.value).lower() or "check" in str(error.value).lower()
    session.rollback()


def test_capacity_min_equal_max_allowed(session, make_space) -> None:
    """上下限相等合法，表示只有一种容量。"""
    space = make_space(capacity_min=6, capacity_max=6)
    session.commit()
    assert space.id is not None
    assert session.scalar(select(func.count(SiteSpace.id))) == 1


def test_negative_area_rejected(session, raw_insert_space) -> None:
    """面积为负时检查约束拒绝。"""
    with pytest.raises(IntegrityError):
        raw_insert_space(area_sqm=-1)
    session.rollback()


def test_summary_over_80_chars_rejected_by_model(make_space) -> None:
    """摘要 81 字在模型层就被拒，报错信息带实际字数。"""
    with pytest.raises(ValueError) as error:
        make_space(summary="摘" * 81)
    assert "81" in str(error.value)


def test_summary_over_80_chars_rejected_by_database(session, raw_insert_space) -> None:
    """绕过模型直插 81 字摘要，数据库仍然拒绝。

    PostgreSQL 先由 VARCHAR(80) 类型宽度抛 DataError（SQLSTATE 22001），
    根本到不了 CHECK；SQLite 不强制 VARCHAR 长度，由 ck_site_space_summary_length 的
    IntegrityError 拦截。两种方言都不得写入 81 字摘要。
    """
    dialect = session.get_bind().dialect.name
    with pytest.raises((IntegrityError, DataError)) as error:
        raw_insert_space(summary="摘" * 81)
    session.rollback()
    assert isinstance(error.value, DataError if dialect == "postgresql" else IntegrityError)


def test_summary_exactly_80_chars_allowed(session, make_space) -> None:
    """恰好 80 字合法，边界值不误伤。"""
    space = make_space(summary="摘" * 80)
    session.commit()
    assert len(space.summary) == 80


def test_summary_with_spaces_trimmed(make_space) -> None:
    """摘要两端空白被裁剪后再算长度。"""
    space = make_space(summary="  临窗工位区摘要  ")
    assert space.summary == "临窗工位区摘要"


def test_unknown_space_type_rejected(session, raw_insert_space) -> None:
    """space_type 只能取六种枚举值，其他取值由 CHECK 拒绝。"""
    with pytest.raises(IntegrityError):
        raw_insert_space(space_type="rooftop_terrace")
    session.rollback()


def test_unknown_facility_code_rejected(session, make_space, sql_insert) -> None:
    """facility_code 只能取十二项，越界取值由数据库 CHECK 拒绝。"""
    space = make_space()
    session.flush()
    with pytest.raises(IntegrityError):
        sql_insert(
            "site_space_facility",
            id=uuid.uuid4(),
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            space_id=space.id,
            facility_code="sauna",
        )
    session.rollback()

def test_duplicate_slug_in_same_tenant_rejected(session, make_space) -> None:
    """同一 org/site 下 slug 唯一。"""
    make_space(slug="shared-slug")
    session.flush()
    make_space(slug="shared-slug")
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_same_slug_in_other_site_allowed(session, make_space) -> None:
    """不同场地下同名 slug 互不影响，符合多场地复用同一套版面。"""
    make_space(slug="reused-slug")
    session.flush()
    make_space(slug="reused-slug", site_id=uuid.uuid4())
    session.commit()
    assert session.scalar(select(func.count(SiteSpace.id))) == 2


def test_duplicate_facility_rejected(session, make_space) -> None:
    """同一空间同一设施只允许一行。"""
    space = make_space()
    space.facilities.append(
        SiteSpaceFacility(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            facility_code=FacilityCode.WIFI,
        )
    )
    space.facilities.append(
        SiteSpaceFacility(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            facility_code=FacilityCode.WIFI,
        )
    )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_duplicate_gallery_media_rejected(session, make_space) -> None:
    """同一空间同一媒体只允许出现一次。"""
    space = make_space()
    media = uuid.uuid4()
    for order in (10, 20):
        space.gallery.append(
            SiteSpaceGallery(
                org_id=SEED_ORG_ID,
                site_id=SEED_SITE_ID,
                created_by=SEED_OPERATOR_ID,
                media_id=media,
                sort_order=order,
            )
        )
    with pytest.raises(IntegrityError):
        session.flush()
    session.rollback()


def test_child_row_requires_existing_space(session, sql_insert) -> None:
    """外键生效：指向不存在空间的设施行无法写入。"""
    with pytest.raises(IntegrityError):
        sql_insert(
            "site_space_facility",
            id=uuid.uuid4(),
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            space_id=uuid.uuid4(),
            facility_code="wifi",
        )
    session.rollback()


def test_hard_delete_cascades_to_children(session, make_space) -> None:
    """直接删空间行时，子表由数据库级联删除。"""
    space = make_space()
    space.facilities.append(
        SiteSpaceFacility(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            facility_code=FacilityCode.COFFEE,
        )
    )
    space.gallery.append(
        SiteSpaceGallery(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            media_id=uuid.uuid4(),
            sort_order=10,
        )
    )
    session.commit()
    space_id = space.id
    session.expunge_all()

    session.execute(delete(SiteSpace.__table__).where(SiteSpace.__table__.c.id == space_id))
    session.flush()
    assert session.scalar(select(func.count(SiteSpaceFacility.id))) == 0
    assert session.scalar(select(func.count(SiteSpaceGallery.id))) == 0


def test_soft_delete_hides_space_but_keeps_row(session, make_space) -> None:
    """软删除后列表接口不可见，行数据仍在库中。"""
    space = make_space()
    session.commit()
    assert len(list_published_spaces(
        session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID
    )) == 1

    soft_delete_space(session, space)
    session.commit()

    assert list_published_spaces(
        session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID
    ) == []
    assert session.scalar(select(func.count(SiteSpace.id))) == 1
    assert space.deleted_at is not None
    assert space.is_deleted is True


def test_draft_space_not_listed(session, make_space) -> None:
    """未发布的空间不出现在官网列表。"""
    make_space(status=SpaceStatus.DRAFT)
    session.commit()
    assert list_published_spaces(
        session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID
    ) == []


def test_other_tenant_not_listed(session, make_space) -> None:
    """租户隔离：其他 org 的空间不会串到当前站点列表。"""
    make_space()
    session.commit()
    assert list_published_spaces(
        session, org_id=uuid.uuid4(), site_id=SEED_SITE_ID
    ) == []


def test_space_type_roundtrip_values(session, make_space) -> None:
    """六种业态都能落库并读回同一枚举成员。"""
    for index, space_type in enumerate(SpaceType):
        make_space(slug=f"type-case-{index}", space_type=space_type)
    session.commit()
    stored = set(session.scalars(select(SiteSpace.space_type)).all())
    assert stored == set(SpaceType)