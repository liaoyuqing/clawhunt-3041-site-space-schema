"""种子数据用例：六个空间、六种业态、十二项设施、可重复执行。"""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.db import session_factory, session_scope
from app.enums import FacilityCode, SpaceStatus, SpaceType, enum_values
from app.media_stub import media_id_for, resolve
from app.models import SiteSpace, SiteSpaceFacility, SiteSpaceGallery
from app.repositories import count_spaces_by_type, facility_code_coverage
from app.seed import SEED_ORG_ID, SEED_SITE_ID, SPACE_SPECS, seed, space_id_for


@pytest.fixture()
def seeded_session(migrated_engine):
    """跑一遍种子脚本后返回会话。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        seed(db_session)
    with session_scope(factory) as db_session:
        yield db_session


def test_six_spaces_and_six_types(seeded_session) -> None:
    """六个空间，space_type 六种取值各出现一次。"""
    total = seeded_session.scalar(select(func.count(SiteSpace.id)))
    assert total == 6
    counts = count_spaces_by_type(
        seeded_session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID
    )
    assert set(counts) == set(enum_values(SpaceType))
    assert all(value == 1 for value in counts.values())


def test_facility_and_gallery_totals(seeded_session) -> None:
    """设施 25 行、图集 19 行，与种子声明一致。"""
    facilities = seeded_session.scalar(select(func.count(SiteSpaceFacility.id)))
    gallery = seeded_session.scalar(select(func.count(SiteSpaceGallery.id)))
    assert facilities == 25
    assert gallery == 19


def test_all_twelve_facility_codes_used(seeded_session) -> None:
    """十二项设施编码全部被种子数据用到。"""
    used = facility_code_coverage(
        seeded_session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID
    )
    assert used == set(enum_values(FacilityCode))


def test_seed_is_idempotent(migrated_engine) -> None:
    """重复执行不新增行，第二次全部跳过。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        first = seed(db_session)
    with session_scope(factory) as db_session:
        second = seed(db_session)
    assert first.spaces == 6
    assert second.spaces == 0
    assert second.skipped == 6
    with session_scope(factory) as db_session:
        assert db_session.scalar(select(func.count(SiteSpace.id))) == 6
        assert db_session.scalar(select(func.count(SiteSpaceGallery.id))) == 19


def test_seed_reset_rebuilds_same_ids(migrated_engine) -> None:
    """reset 后重建，主键由 slug 决定，保持一致。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        seed(db_session)
        before = set(db_session.scalars(select(SiteSpace.id)).all())
    with session_scope(factory) as db_session:
        report = seed(db_session, reset=True)
        after = set(db_session.scalars(select(SiteSpace.id)).all())
    assert report.spaces == 6
    assert before == after
    assert space_id_for("yunqi-lounge") in after


def test_seeded_summaries_within_limit(seeded_session) -> None:
    """种子摘要都不超过 80 字。"""
    rows = seeded_session.scalars(select(SiteSpace.summary)).all()
    assert len(rows) == 6
    assert max(len(text) for text in rows) <= 80


def test_cover_media_is_first_gallery_item(seeded_session) -> None:
    """封面取该空间图集第一张，且能在媒体桩中解析。"""
    spaces = seeded_session.scalars(
        select(SiteSpace).order_by(SiteSpace.sort_order)
    ).all()
    for space in spaces:
        first = sorted(space.gallery, key=lambda row: row.sort_order)[0]
        assert space.cover_media_id == first.media_id
        assert resolve(space.cover_media_id) is not None


def test_seeded_spaces_published(seeded_session) -> None:
    """种子空间全部为 published，官网可直接展示。"""
    statuses = set(seeded_session.scalars(select(SiteSpace.status)).all())
    assert statuses == {SpaceStatus.PUBLISHED}


def test_gallery_captions_match_media_catalog(seeded_session) -> None:
    """图集文案来自媒体桩标题，两处一致。"""
    rows = seeded_session.scalars(select(SiteSpaceGallery)).all()
    for row in rows:
        asset = resolve(row.media_id)
        assert asset is not None
        assert row.caption == asset.caption


def test_specs_define_six_slugs() -> None:
    """种子声明本身有六个 slug 且不重复。"""
    slugs = [spec.slug for spec in SPACE_SPECS]
    assert len(slugs) == 6
    assert len(set(slugs)) == 6
    assert {spec.space_type for spec in SPACE_SPECS} == set(SpaceType)


def test_media_ids_are_deterministic() -> None:
    """媒体 id 由命名决定，重复播种结果稳定。"""
    assert media_id_for("qingyu-open-desk-01") == media_id_for("qingyu-open-desk-01")
