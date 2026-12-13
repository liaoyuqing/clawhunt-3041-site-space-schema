"""空间图集表：媒体中心的图片/视频按展示顺序挂到空间下。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import CheckConstraint, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, BusinessFieldsMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.site_space import SiteSpace


class SiteSpaceGallery(Base, UUIDPrimaryKeyMixin, BusinessFieldsMixin):
    """图集行：media_id 指向媒体中心，caption 为展示文案。"""

    __tablename__ = "site_space_gallery"

    space_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(),
        sa.ForeignKey("site_space.id", ondelete="CASCADE"),
        nullable=False,
    )
    media_id: Mapped[uuid.UUID] = mapped_column(sa.Uuid(), nullable=False)
    sort_order: Mapped[int] = mapped_column(
        sa.Integer, nullable=False, server_default=text("0")
    )
    caption: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)

    space: Mapped["SiteSpace"] = relationship(
        "SiteSpace", back_populates="gallery"
    )

    __table_args__ = (
        UniqueConstraint(
            "space_id", "media_id", name="uq_site_space_gallery_space_media"
        ),
        CheckConstraint("sort_order >= 0", name="sort_order_non_negative"),
        Index("ix_site_space_gallery_space_sort", "space_id", "sort_order"),
    )

    def __repr__(self) -> str:
        return f"<SiteSpaceGallery {self.space_id} {self.media_id}>"
