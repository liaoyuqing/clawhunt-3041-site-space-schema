"""只读接口：官网与小程序会员端读取空间介绍，价格字段在契约层就不存在。"""

import uuid
from dataclasses import dataclass
from typing import Annotated, Iterator

from fastapi import Depends, FastAPI, Header, HTTPException
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from app.config import database_url
from app.db import create_db_engine, session_factory
from app.repositories import get_space_by_slug, list_published_spaces
from app.schemas import SpaceDetailOut, SpaceSummaryOut


@dataclass(frozen=True)
class TenantRef:
    """网关透传的租户范围：成员企业 org 与场地 site。"""

    org_id: uuid.UUID
    site_id: uuid.UUID


def _parse_uuid(value: str, header_name: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=400,
            detail=f"{header_name} 必须是 UUID",
        ) from None


def create_app(engine: Engine | None = None) -> FastAPI:
    """应用工厂：测试可注入独立引擎，生产按 DATABASE_URL 建连。"""
    resolved_engine = engine or create_db_engine(database_url())
    factory = session_factory(resolved_engine)

    application = FastAPI(
        title="会员空间平台 · 空间介绍只读接口",
        version="0.1.0",
        description="官网与小程序会员端读取空间、设施与图集；契约内不含价格字段。",
    )
    application.state.engine = resolved_engine

    def get_session() -> Iterator[Session]:
        session = factory()
        try:
            yield session
        finally:
            session.close()

    def get_tenant(
        x_org_id: Annotated[str, Header(alias="X-Org-Id")],
        x_site_id: Annotated[str, Header(alias="X-Site-Id")],
    ) -> TenantRef:
        """租户由网关在请求头透传；本服务不自行推断租户。"""
        return TenantRef(
            org_id=_parse_uuid(x_org_id, "X-Org-Id"),
            site_id=_parse_uuid(x_site_id, "X-Site-Id"),
        )

    @application.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @application.get("/api/v1/site-spaces", response_model=list[SpaceSummaryOut])
    def list_site_spaces(
        tenant: Annotated[TenantRef, Depends(get_tenant)],
        session: Annotated[Session, Depends(get_session)],
    ) -> list[SpaceSummaryOut]:
        """官网空间列表：只返回 published 且未删除的空间。"""
        rows = list_published_spaces(
            session, org_id=tenant.org_id, site_id=tenant.site_id
        )
        return [SpaceSummaryOut.from_space(row) for row in rows]

    @application.get("/api/v1/site-spaces/{slug}", response_model=SpaceDetailOut)
    def get_site_space(
        slug: str,
        tenant: Annotated[TenantRef, Depends(get_tenant)],
        session: Annotated[Session, Depends(get_session)],
    ) -> SpaceDetailOut:
        """空间详情：含富文本正文、设施清单与图集。"""
        space = get_space_by_slug(
            session,
            org_id=tenant.org_id,
            site_id=tenant.site_id,
            slug=slug,
        )
        if space is None:
            raise HTTPException(status_code=404, detail="空间不存在或已下架")
        return SpaceDetailOut.from_space(space)

    return application


app = create_app()