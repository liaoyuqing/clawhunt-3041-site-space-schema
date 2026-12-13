"""媒体中心接口桩：本单只存 media_id，标题与尺寸等元数据由桩提供。"""

from __future__ import annotations

import uuid
from dataclasses import dataclass

MEDIA_NAMESPACE = uuid.UUID("5f4a8e2c-9b31-4d7a-8c60-2e9d1f3a7b54")


@dataclass(frozen=True)
class MediaAsset:
    """媒体元数据：不携带播放地址，真实地址由媒体中心工单返回。"""

    media_id: uuid.UUID
    kind: str
    caption: str
    width: int
    height: int


_SEED_ASSETS: tuple[tuple[str, str, str, int, int], ...] = (
    ("qingyu-open-desk-01", "image", "工位区临窗排布全景", 1600, 900),
    ("qingyu-open-desk-02", "image", "独立储物柜与快递架", 1600, 900),
    ("qingyu-open-desk-03", "image", "共享打印区", 1600, 900),
    ("lantan-private-office-01", "image", "六人独立办公室内景", 1600, 900),
    ("lantan-private-office-02", "image", "独立淋浴间", 1600, 900),
    ("lantan-private-office-03", "image", "门禁与前台走廊", 1600, 900),
    ("muxi-meeting-room-01", "image", "八人洽谈桌与投屏", 1600, 900),
    ("muxi-meeting-room-02", "image", "白板墙与视频会议机位", 1600, 900),
    ("muxi-meeting-room-03", "image", "洽谈室隔音门细节", 1600, 900),
    ("shiguang-event-hall-01", "image", "路演厅阶梯座位", 1920, 1080),
    ("shiguang-event-hall-02", "image", "舞台灯光与双机位", 1920, 1080),
    ("shiguang-event-hall-03", "image", "签到区与茶歇台", 1920, 1080),
    ("shiguang-event-hall-04", "video", "路演厅布场延时片段", 1920, 1080),
    ("yunqi-lounge-01", "image", "会客廊沙发区", 1600, 900),
    ("yunqi-lounge-02", "image", "母婴室内部", 1600, 900),
    ("yunqi-lounge-03", "image", "无障碍卫生间入口", 1600, 900),
    ("huisheng-podcast-studio-01", "image", "播客间吸音墙与话筒", 1600, 900),
    ("huisheng-podcast-studio-02", "image", "调音台与监听位", 1600, 900),
    ("huisheng-podcast-studio-03", "video", "播客间设备自检片段", 1920, 1080),
)


def media_id_for(slug: str) -> uuid.UUID:
    """按稳定命名生成媒体标识，重复播种得到同一批 id。"""
    return uuid.uuid5(MEDIA_NAMESPACE, f"media:{slug}")


_CATALOG: dict[uuid.UUID, MediaAsset] = {
    media_id_for(slug): MediaAsset(
        media_id=media_id_for(slug),
        kind=kind,
        caption=caption,
        width=width,
        height=height,
    )
    for slug, kind, caption, width, height in _SEED_ASSETS
}


def resolve(media_id: uuid.UUID | None) -> MediaAsset | None:
    """按 id 取媒体元数据；本单之外的 id 返回 None，由调用方决定降级展示。"""
    if media_id is None:
        return None
    return _CATALOG.get(media_id)


def catalog() -> tuple[MediaAsset, ...]:
    """桩内全部媒体，按声明顺序返回。"""
    return tuple(_CATALOG.values())
