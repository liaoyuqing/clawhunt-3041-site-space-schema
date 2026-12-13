"""三张表的受控取值。枚举以 VARCHAR + CHECK 落地，PostgreSQL 与 SQLite 行为一致。"""

from __future__ import annotations

import enum
from typing import TypeVar

import sqlalchemy as sa

E = TypeVar("E", bound=enum.Enum)


class SpaceType(str, enum.Enum):
    """空间业态，六种取值与本单要求一一对应。"""

    OPEN_DESK = "open_desk"
    PRIVATE_OFFICE = "private_office"
    MEETING_ROOM = "meeting_room"
    EVENT_HALL = "event_hall"
    LOUNGE = "lounge"
    PODCAST_STUDIO = "podcast_studio"


class FacilityCode(str, enum.Enum):
    """配套设施编码，固定十二项。"""

    PROJECTOR = "projector"
    WHITEBOARD = "whiteboard"
    VIDEO_CONF = "video_conf"
    PHONE_BOOTH = "phone_booth"
    COFFEE = "coffee"
    LOCKER = "locker"
    SHOWER = "shower"
    ACCESSIBLE_TOILET = "accessible_toilet"
    PRINTER = "printer"
    WIFI = "wifi"
    PARKING = "parking"
    MOTHER_ROOM = "mother_room"


class SpaceStatus(str, enum.Enum):
    """空间上下架状态。官网只展示 published；归档态仅内部可见。"""

    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


def enum_values(enum_cls: type[enum.Enum]) -> tuple[str, ...]:
    """枚举成员取值（按声明顺序），用于种子、测试与文档校验。"""
    return tuple(member.value for member in enum_cls)


def enum_column(enum_cls: type[E], name: str, length: int = 32) -> sa.Enum:
    """构造可移植的枚举列类型：VARCHAR + CHECK，迁移可逆且不依赖原生类型。"""
    return sa.Enum(
        enum_cls,
        name=name,
        native_enum=False,
        create_constraint=True,
        validate_strings=True,
        length=length,
        values_callable=lambda members: [member.value for member in members],
    )
