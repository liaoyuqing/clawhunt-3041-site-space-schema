"""模型行为：主键类型、时间戳、枚举落库形态、关系排序与服务端默认值。"""

from __future__ import annotations

import uuid

import sqlalchemy as sa

from app.enums import FacilityCode, SpaceStatus, SpaceType
from app.models import Base, SiteSpace, SiteSpaceFacility, SiteSpaceGallery
from app.seed import SEED_OPERATOR_ID, SEED_ORG_ID, SEED_SITE_ID


def test_uuid_primary_key_and_timestamps(session, make_space) -> None:
    """主键为 UUID，创建与更新时间由数据库默认值填充。"""
    space = make_space()
    session.commit()
    assert isinstance(space.id, uuid.UUID)
    assert space.created_at is not None
    assert space.updated_at is not None


def test_space_type_stored_as_declared_value(session, make_space) -> None:
    """枚举以声明值（小写蛇形）落库，不是成员名。"""
    make_space(space_type=SpaceType.PODCAST_STUDIO)
    session.commit()
    stored = session.execute(
        sa.text("select space_type from site_space limit 1")
    ).scalar_one()
    assert stored == "podcast_studio"


def test_status_stored_as_declared_value(session, make_space) -> None:
    """状态同样按声明值落库。"""
    make_space(status=SpaceStatus.DRAFT)
    session.commit()
    stored = session.execute(
        sa.text("select status from site_space limit 1")
    ).scalar_one()
    assert stored == "draft"


def test_gallery_sorted_by_sort_order(session, make_space) -> None:
    """图集按 sort_order 升序返回，与写入顺序无关。"""
    space = make_space()
    for order in (30, 10, 20):
        space.gallery.append(
            SiteSpaceGallery(
                org_id=SEED_ORG_ID,
                site_id=SEED_SITE_ID,
                created_by=SEED_OPERATOR_ID,
                media_id=uuid.uuid4(),
                sort_order=order,
            )
        )
    session.commit()
    session.refresh(space)
    assert [row.sort_order for row in space.gallery] == [10, 20, 30]


def test_facilities_sorted_by_code(session, make_space) -> None:
    """设施按编码字母序返回，展示稳定。"""
    space = make_space()
    for code in (FacilityCode.WIFI, FacilityCode.COFFEE, FacilityCode.LOCKER):
        space.facilities.append(
            SiteSpaceFacility(
                org_id=SEED_ORG_ID,
                site_id=SEED_SITE_ID,
                created_by=SEED_OPERATOR_ID,
                facility_code=code,
            )
        )
    session.commit()
    session.refresh(space)
    codes = [row.facility_code.value for row in space.facilities]
    assert codes == ["coffee", "locker", "wifi"]


def test_rich_text_description_roundtrip(session, make_space) -> None:
    """富文本正文原样存取，包含段落、列表与强调标签。"""
    html = "<p>工位区<strong>临窗</strong></p><ul><li>储物柜</li></ul>"
    space = make_space(description=html)
    session.commit()
    session.expire_all()
    loaded = session.get(SiteSpace, space.id)
    assert loaded is not None
    assert loaded.description == html


def test_server_defaults_applied(session) -> None:
    """capacity_min、sort_order、status 未显式赋值时取服务端默认值。"""
    space_id = uuid.uuid4()
    session.execute(
        sa.insert(Base.metadata.tables["site_space"]).values(
            id=space_id,
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_OPERATOR_ID,
            slug="defaults-case",
            name="默认值用例",
            floor_label="9F",
            area_sqm=20,
            capacity_max=4,
            space_type="lounge",
            summary="默认值用例摘要",
            description="<p>默认值用例正文</p>",
        )
    )
    session.commit()
    row = session.execute(
        sa.text("select capacity_min, sort_order, status from site_space")
    ).one()
    assert row[0] == 1
    assert row[1] == 0
    assert row[2] == "draft"


def test_is_deleted_flag(make_space) -> None:
    """未删除时 is_deleted 为假。"""
    assert make_space().is_deleted is False
