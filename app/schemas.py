"""对外响应结构：只暴露官网需要的字段，价格类字段不在本层出现。"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, Field

from app.enums import FacilityCode, SpaceStatus, SpaceType
from app.media_stub import MediaAsset, resolve
from app.models import SiteSpace


class MediaOut(BaseModel):
    """媒体元数据（来自媒体中心桩，不含播放地址）。"""

    media_id: uuid.UUID
    kind: str
    caption: str
    width: int
    height: int

    @classmethod
    def from_asset(cls, asset: MediaAsset | None) -> MediaOut | None:
        if asset is None:
            return None
        return cls(
            media_id=asset.media_id,
            kind=asset.kind,
            caption=asset.caption,
            width=asset.width,
            height=asset.height,
        )


class FacilityOut(BaseModel):
    """设施行：编码取十二项之一，note 为现场说明。"""

    model_config = ConfigDict(from_attributes=True)

    facility_code: FacilityCode
    note: str | None = None


class GalleryOut(BaseModel):
    """图集行：media_id 对应媒体中心条目，caption 为展示文案。"""

    model_config = ConfigDict(from_attributes=True)

    media_id: uuid.UUID
    sort_order: int
    caption: str | None = None
    media: MediaOut | None = None


class SpaceSummaryOut(BaseModel):
    """列表卡片字段。"""

    id: uuid.UUID
    slug: str
    name: str
    floor_label: str
    area_sqm: int
    capacity_min: int
    capacity_max: int
    space_type: SpaceType
    summary: str = Field(max_length=80)
    cover_media_id: uuid.UUID | None = None
    cover_media: MediaOut | None = None
    sort_order: int
    status: SpaceStatus

    @classmethod
    def from_space(cls, space: SiteSpace) -> SpaceSummaryOut:
        return cls(
            id=space.id,
            slug=space.slug,
            name=space.name,
            floor_label=space.floor_label,
            area_sqm=space.area_sqm,
            capacity_min=space.capacity_min,
            capacity_max=space.capacity_max,
            space_type=space.space_type,
            summary=space.summary,
            cover_media_id=space.cover_media_id,
            cover_media=MediaOut.from_asset(resolve(space.cover_media_id)),
            sort_order=space.sort_order,
            status=space.status,
        )


class SpaceDetailOut(SpaceSummaryOut):
    """详情字段：正文富文本、设施清单与图集。"""

    description: str
    facilities: list[FacilityOut] = Field(default_factory=list)
    gallery: list[GalleryOut] = Field(default_factory=list)

    @classmethod
    def from_space(cls, space: SiteSpace) -> SpaceDetailOut:
        summary = SpaceSummaryOut.from_space(space)
        return cls(
            **summary.model_dump(),
            description=space.description,
            facilities=[FacilityOut.model_validate(row) for row in space.facilities],
            gallery=[
                GalleryOut(
                    media_id=row.media_id,
                    sort_order=row.sort_order,
                    caption=row.caption,
                    media=MediaOut.from_asset(resolve(row.media_id)),
                )
                for row in space.gallery
            ],
        )
