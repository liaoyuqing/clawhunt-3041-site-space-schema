"""空间设施关联表：一个空间可挂多项设施，同一设施不重复。"""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING

import sqlalchemy as sa
from sqlalchemy import UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.enums import FacilityCode, enum_column
from app.models.base import Base, BusinessFieldsMixin, UUIDPrimaryKeyMixin

if TYPE_CHECKING:
    from app.models.site_space import SiteSpace


class SiteSpaceFacility(Base, UUIDPrimaryKeyMixin, BusinessFieldsMixin):
    """设施明细行：facility_code 取十二项受控值之一，note 存补充说明。"""

    __tablename__ = "site_space_facility"

    space_id: Mapped[uuid.UUID] = mapped_column(
        sa.Uuid(),
        sa.ForeignKey("site_space.id", ondelete="CASCADE"),
        nullable=False,
    )
    facility_code: Mapped[FacilityCode] = mapped_column(
        enum_column(FacilityCode, "facility_code_enum"), nullable=False
    )
    note: Mapped[str | None] = mapped_column(sa.String(200), nullable=True)

    space: Mapped["SiteSpace"] = relationship(
        "SiteSpace", back_populates="facilities"
    )

    __table_args__ = (
        UniqueConstraint(
            "space_id", "facility_code", name="uq_site_space_facility_space_code"
        ),
    )

    def __repr__(self) -> str:
        return f"<SiteSpaceFacility {self.space_id} {self.facility_code}>"
