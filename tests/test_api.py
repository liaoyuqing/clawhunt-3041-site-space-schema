"""只读接口用例：列表、详情、软删除可见性、契约内无价格字段。"""

from __future__ import annotations

import re
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.api import create_app
from app.db import session_factory, session_scope
from app.enums import SpaceStatus
from app.models import SiteSpace
from app.repositories import soft_delete_space
from app.seed import SEED_ORG_ID, SEED_SITE_ID, seed

PRICE_PATTERN = re.compile(r"(price|amount|fee|cost|currency|charge|deposit)", re.I)
TENANT_HEADERS = {
    "X-Org-Id": str(SEED_ORG_ID),
    "X-Site-Id": str(SEED_SITE_ID),
}


@pytest.fixture()
def client(migrated_engine):
    """建库播种后启动应用，使用注入引擎而非默认库。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        seed(db_session)
    with TestClient(create_app(migrated_engine)) as test_client:
        yield test_client


def test_healthz(client) -> None:
    """存活探针。"""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_list_returns_six_ordered_spaces(client) -> None:
    """列表返回六个已发布空间，按 sort_order 升序。"""
    response = client.get("/api/v1/site-spaces", headers=TENANT_HEADERS)
    assert response.status_code == 200
    rows = response.json()
    assert len(rows) == 6
    assert [row["sort_order"] for row in rows] == [10, 20, 30, 40, 50, 60]
    assert {row["space_type"] for row in rows} == {
        "open_desk",
        "private_office",
        "meeting_room",
        "event_hall",
        "lounge",
        "podcast_studio",
    }


def test_detail_includes_facilities_and_gallery(client) -> None:
    """详情含设施清单、图集与媒体元数据。"""
    response = client.get("/api/v1/site-spaces/qingyu-open-desk", headers=TENANT_HEADERS)
    assert response.status_code == 200
    payload = response.json()
    assert payload["name"] == "青隅共享工位区"
    assert len(payload["facilities"]) == 5
    assert len(payload["gallery"]) == 3
    assert payload["cover_media"]["kind"] == "image"
    assert payload["facilities"][0]["note"]
    assert payload["gallery"][0]["caption"] == payload["cover_media"]["caption"]


def test_detail_404_for_unknown_slug(client) -> None:
    """未登记 slug 返回 404 而不是空对象。"""
    response = client.get("/api/v1/site-spaces/no-such-space", headers=TENANT_HEADERS)
    assert response.status_code == 404


def test_soft_deleted_space_404_and_hidden(client, migrated_engine) -> None:
    """软删除后详情 404、列表同步减少。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        space = db_session.scalars(
            select(SiteSpace).where(SiteSpace.slug == "yunqi-lounge")
        ).one()
        soft_delete_space(db_session, space)

    detail = client.get("/api/v1/site-spaces/yunqi-lounge", headers=TENANT_HEADERS)
    assert detail.status_code == 404
    listing = client.get("/api/v1/site-spaces", headers=TENANT_HEADERS)
    assert len(listing.json()) == 5


def test_draft_space_hidden_from_list(client, migrated_engine) -> None:
    """草稿态不出现在列表与详情。"""
    factory = session_factory(migrated_engine)
    with session_scope(factory) as db_session:
        space = db_session.scalars(
            select(SiteSpace).where(SiteSpace.slug == "muxi-meeting-room")
        ).one()
        space.status = SpaceStatus.DRAFT

    listing = client.get("/api/v1/site-spaces", headers=TENANT_HEADERS)
    assert len(listing.json()) == 5
    detail = client.get("/api/v1/site-spaces/muxi-meeting-room", headers=TENANT_HEADERS)
    assert detail.status_code == 404


def test_payload_has_no_price_fields(client) -> None:
    """响应体中没有任何价格类字段。"""
    listing = client.get("/api/v1/site-spaces", headers=TENANT_HEADERS).json()
    detail = client.get("/api/v1/site-spaces/shiguang-event-hall", headers=TENANT_HEADERS).json()
    keys: set[str] = set()
    for row in listing:
        keys.update(row)
    keys.update(detail)
    assert [key for key in keys if PRICE_PATTERN.search(key)] == []


def test_openapi_contract_has_no_price_property(client) -> None:
    """OpenAPI 组件里也不存在价格字段，契约层就隔离了定价。"""
    schema = client.get("/openapi.json").json()
    components = schema["components"]["schemas"]
    offenders: list[str] = []
    for name, definition in components.items():
        for prop in definition.get("properties", {}):
            if PRICE_PATTERN.search(prop):
                offenders.append(f"{name}.{prop}")
    assert offenders == []


def test_missing_tenant_headers_rejected(client) -> None:
    """缺少租户头时接口拒绝服务，不猜测租户。"""
    response = client.get("/api/v1/site-spaces")
    assert response.status_code == 422


def test_bad_tenant_header_returns_400(client) -> None:
    """租户头不是 UUID 时返回 400。"""
    headers = {"X-Org-Id": "not-a-uuid", "X-Site-Id": str(SEED_SITE_ID)}
    response = client.get("/api/v1/site-spaces", headers=headers)
    assert response.status_code == 400


def test_other_tenant_sees_empty_list(client) -> None:
    """其他租户拿到空列表，不串数据。"""
    headers = {
        "X-Org-Id": str(uuid.uuid4()),
        "X-Site-Id": str(SEED_SITE_ID),
    }
    response = client.get("/api/v1/site-spaces", headers=headers)
    assert response.status_code == 200
    assert response.json() == []
