"""种子数据：六个虚构空间，覆盖 space_type 六种取值与 facility_code 十二项全部取值。"""

from __future__ import annotations

import argparse
import sys
import uuid
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import database_url
from app.db import create_db_engine, session_factory, session_scope
from app.enums import FacilityCode, SpaceStatus, SpaceType
from app.media_stub import media_id_for, resolve
from app.models import SiteSpace, SiteSpaceFacility, SiteSpaceGallery

SPACE_NAMESPACE = uuid.UUID("b1d7c3f5-2a48-4e6b-9f07-6c3d8a1e5b20")
SEED_ORG_ID = uuid.UUID("0c5f8a41-3b2d-4f79-8e16-9a4b7c2d5e03")
SEED_SITE_ID = uuid.UUID("7a2e6c90-1d4b-4a3f-b58c-3e9f0b6d2a17")
SEED_OPERATOR_ID = uuid.UUID("d84b0f2a-6c15-4b8e-a379-5f1c2e7b9d40")


@dataclass(frozen=True)
class SpaceSpec:
    """一个虚构空间的完整描述，含设施与图集排布。"""

    slug: str
    name: str
    floor_label: str
    area_sqm: int
    capacity_min: int
    capacity_max: int
    space_type: SpaceType
    summary: str
    description: str
    sort_order: int
    facilities: tuple[tuple[FacilityCode, str | None], ...]
    gallery: tuple[str, ...]

    @property
    def media_id(self) -> uuid.UUID:
        """封面媒体：取该空间图集第一张。"""
        return media_id_for(self.gallery[0])


SPACE_SPECS: tuple[SpaceSpec, ...] = (
    SpaceSpec(
        slug="qingyu-open-desk",
        name="青隅共享工位区",
        floor_label="3F 东区",
        area_sqm=420,
        capacity_min=1,
        capacity_max=24,
        space_type=SpaceType.OPEN_DESK,
        summary="临窗排布的共享工位区，24 个工位配独立储物柜与单人电话亭，适合个人与两人小队短租。",
        description=(
            "<p>工位区沿东向落地窗排布，自然采光覆盖全天。每个工位配独立电源与"
            "<strong>24 个储物柜</strong>，可按月短租。</p>"
            "<h3>使用须知</h3>"
            "<ul><li>工位预约以整点为界，最早可提前 14 天</li>"
            "<li>电话与视频通话请移步单人电话亭</li>"
            "<li>打印额度按月结算，超出部分另行登记</li></ul>"
            "<blockquote>现场不设固定座位，入场后按当日指引入座。</blockquote>"
        ),
        sort_order=10,
        facilities=(
            (FacilityCode.WIFI, "全区域双频覆盖"),
            (FacilityCode.COFFEE, "自助咖啡机 2 台"),
            (FacilityCode.LOCKER, "24 个独立储物柜"),
            (FacilityCode.PRINTER, "共享打印与扫描一体机"),
            (FacilityCode.PHONE_BOOTH, "单人电话亭 2 间"),
        ),
        gallery=("qingyu-open-desk-01", "qingyu-open-desk-02", "qingyu-open-desk-03"),
    ),
    SpaceSpec(
        slug="lantan-private-office",
        name="澜台独立办公室",
        floor_label="5F-02",
        area_sqm=96,
        capacity_min=2,
        capacity_max=8,
        space_type=SpaceType.PRIVATE_OFFICE,
        summary="六人独立办公室，配专属门禁、独立淋浴间与文件柜，适合成建制团队整包入驻。",
        description=(
            "<p>办公室为独立隔断空间，含 6 个固定座位与 1 个洽谈角，门禁与主办公区"
            "分离。</p>"
            "<h3>交付标准</h3>"
            "<ul><li>独立淋浴间与更衣柜</li>"
            "<li>文件柜与耗材柜各一组</li>"
            "<li>网络独立出口，与共享区互不影响</li></ul>"
            "<blockquote>整包入驻按季度起签，具体条款以商务约定为准。</blockquote>"
        ),
        sort_order=20,
        facilities=(
            (FacilityCode.WIFI, "独立网络出口"),
            (FacilityCode.PRINTER, "房内桌面打印机"),
            (FacilityCode.LOCKER, "文件柜 2 组"),
            (FacilityCode.SHOWER, "独立淋浴间"),
        ),
        gallery=("lantan-private-office-01", "lantan-private-office-02", "lantan-private-office-03"),
    ),
    SpaceSpec(
        slug="muxi-meeting-room",
        name="木樨洽谈室",
        floor_label="4F-11",
        area_sqm=48,
        capacity_min=4,
        capacity_max=12,
        space_type=SpaceType.MEETING_ROOM,
        summary="八人洽谈桌配双机位投屏与整墙白板，按小时预约，适合方案评审与客户会谈。",
        description=(
            "<p>洽谈室采用整墙白板与隔音门，桌面预留 8 个座位与 2 个旁听位。</p>"
            "<h3>设备</h3>"
            "<ul><li>双机位投屏，支持有线与无线接入</li>"
            "<li>视频会议一体机，含吊装麦克风</li>"
            "<li>白板笔与便签按需补充</li></ul>"
            "<blockquote>超时 15 分钟未离场将按半小时计入内部结算。</blockquote>"
        ),
        sort_order=30,
        facilities=(
            (FacilityCode.PROJECTOR, "激光投影 1 台"),
            (FacilityCode.WHITEBOARD, "整墙白板"),
            (FacilityCode.VIDEO_CONF, "视频会议一体机"),
            (FacilityCode.WIFI, "访客网络与办公网络双 SSID"),
        ),
        gallery=("muxi-meeting-room-01", "muxi-meeting-room-02", "muxi-meeting-room-03"),
    ),
    SpaceSpec(
        slug="shiguang-event-hall",
        name="拾光路演厅",
        floor_label="2F-01",
        area_sqm=320,
        capacity_min=30,
        capacity_max=120,
        space_type=SpaceType.EVENT_HALL,
        summary="阶梯座位 120 席的路演厅，含舞台双机位、签到区与茶歇台，承接发布会与项目路演。",
        description=(
            "<p>路演厅为阶梯固定座位，舞台区可布置双机位与提词屏，后场设签到与茶歇区。</p>"
            "<h3>场地参数</h3>"
            "<ul><li>固定座位 120 席，含 4 个无障碍席位</li>"
            "<li>舞台净宽 8 米，配可移动讲台</li>"
            "<li>签到区与茶歇台各 1 处</li></ul>"
            "<blockquote>活动布场需提前 1 个工作日预约，撤场当晚完成。</blockquote>"
        ),
        sort_order=40,
        facilities=(
            (FacilityCode.PROJECTOR, "舞台主投影加侧屏"),
            (FacilityCode.VIDEO_CONF, "双机位直播推流"),
            (FacilityCode.WIFI, "活动专用 SSID，按场次开通"),
            (FacilityCode.PARKING, "访客车位 10 个，需提前登记"),
            (FacilityCode.ACCESSIBLE_TOILET, "厅外 15 米"),
        ),
        gallery=("shiguang-event-hall-01", "shiguang-event-hall-02", "shiguang-event-hall-03", "shiguang-event-hall-04"),
    ),
    SpaceSpec(
        slug="yunqi-lounge",
        name="云栖会客廊",
        floor_label="6F-03",
        area_sqm=150,
        capacity_min=6,
        capacity_max=30,
        space_type=SpaceType.LOUNGE,
        summary="靠中庭的会客廊，沙发区邻接母婴室与无障碍卫生间，适合非正式面谈与短暂等候。",
        description=(
            "<p>会客廊沿中庭展开，沙发区与高脚桌区以绿植分隔，不设固定座位。</p>"
            "<h3>配套</h3>"
            "<ul><li>自助咖啡与冷热水吧台</li>"
            "<li>母婴室 1 间，独立门禁</li>"
            "<li>无障碍卫生间位于廊道东侧</li></ul>"
            "<blockquote>会客廊不承接需要投影的正式会议。</blockquote>"
        ),
        sort_order=50,
        facilities=(
            (FacilityCode.COFFEE, "自助咖啡与冷热水吧台"),
            (FacilityCode.WIFI, "会客专属 SSID"),
            (FacilityCode.MOTHER_ROOM, "母婴室 1 间"),
            (FacilityCode.ACCESSIBLE_TOILET, "廊道东侧 5 米"),
        ),
        gallery=("yunqi-lounge-01", "yunqi-lounge-02", "yunqi-lounge-03"),
    ),
    SpaceSpec(
        slug="huisheng-podcast-studio",
        name="回声播客间",
        floor_label="7F-08",
        area_sqm=36,
        capacity_min=1,
        capacity_max=6,
        space_type=SpaceType.PODCAST_STUDIO,
        summary="吸音处理的小型录制间，配四路话筒与调音台，按整点预约，可录制访谈与口播。",
        description=(
            "<p>录制间六面吸音处理，控制位与录制位分离，可容纳 1 至 6 人同时录制。</p>"
            "<h3>设备清单</h3>"
            "<ul><li>动圈话筒 4 支，含防喷罩</li>"
            "<li>四路调音台与监听耳机 6 副</li>"
            "<li>录制文件当日导出，不留存原始素材</li></ul>"
            "<blockquote>设备自检约需 10 分钟，已含在预约时长内。</blockquote>"
        ),
        sort_order=60,
        facilities=(
            (FacilityCode.WIFI, "有线优先，无线备用"),
            (FacilityCode.COFFEE, "门外茶水台"),
            (FacilityCode.PRINTER, "脚本与提纲打印"),
        ),
        gallery=("huisheng-podcast-studio-01", "huisheng-podcast-studio-02", "huisheng-podcast-studio-03"),
    ),
)


@dataclass
class SeedReport:
    """播种结果计数，供 CLI 输出与测试断言共用。"""

    spaces: int = 0
    facilities: int = 0
    gallery: int = 0
    skipped: int = 0
    rows: list[dict[str, str]] = field(default_factory=list)


def space_id_for(slug: str) -> uuid.UUID:
    """按 slug 生成稳定主键，重复播种不会产生重复空间。"""
    return uuid.uuid5(SPACE_NAMESPACE, f"site_space:{slug}")


def seed(
    session: Session,
    *,
    org_id: uuid.UUID = SEED_ORG_ID,
    site_id: uuid.UUID = SEED_SITE_ID,
    created_by: uuid.UUID = SEED_OPERATOR_ID,
    reset: bool = False,
) -> SeedReport:
    """写入六个虚构空间；reset 为真时先清空该租户范围的三表数据。"""
    report = SeedReport()
    if reset:
        _reset_scope(session, org_id=org_id, site_id=site_id)

    existing = {
        row.slug
        for row in session.scalars(
            select(SiteSpace).where(
                SiteSpace.org_id == org_id,
                SiteSpace.site_id == site_id,
            )
        )
    }

    for spec in SPACE_SPECS:
        if spec.slug in existing:
            report.skipped += 1
            continue
        space = SiteSpace(
            id=space_id_for(spec.slug),
            org_id=org_id,
            site_id=site_id,
            created_by=created_by,
            slug=spec.slug,
            name=spec.name,
            floor_label=spec.floor_label,
            area_sqm=spec.area_sqm,
            capacity_min=spec.capacity_min,
            capacity_max=spec.capacity_max,
            space_type=spec.space_type,
            summary=spec.summary,
            description=spec.description,
            cover_media_id=spec.media_id,
            sort_order=spec.sort_order,
            status=SpaceStatus.PUBLISHED,
        )
        space.facilities = [
            SiteSpaceFacility(
                org_id=org_id,
                site_id=site_id,
                created_by=created_by,
                facility_code=code,
                note=note,
            )
            for code, note in spec.facilities
        ]
        space.gallery = [
            SiteSpaceGallery(
                org_id=org_id,
                site_id=site_id,
                created_by=created_by,
                media_id=media_id_for(media_slug),
                sort_order=index * 10,
                caption=_caption_for(media_slug),
            )
            for index, media_slug in enumerate(spec.gallery, start=1)
        ]
        session.add(space)
        report.spaces += 1
        report.facilities += len(spec.facilities)
        report.gallery += len(spec.gallery)
        report.rows.append(
            {
                "slug": spec.slug,
                "name": spec.name,
                "space_type": spec.space_type.value,
                "floor_label": spec.floor_label,
                "area_sqm": str(spec.area_sqm),
                "capacity_min": str(spec.capacity_min),
                "capacity_max": str(spec.capacity_max),
                "sort_order": str(spec.sort_order),
                "facilities": str(len(spec.facilities)),
                "gallery": str(len(spec.gallery)),
            }
        )

    session.flush()
    return report


def _caption_for(media_slug: str) -> str:
    """图集文案：复用媒体桩里的标题，保持两处一致。"""
    asset = resolve(media_id_for(media_slug))
    return asset.caption if asset else media_slug


def _reset_scope(session: Session, *, org_id: uuid.UUID, site_id: uuid.UUID) -> None:
    """物理清空指定租户范围的三表数据，仅用于本地演示与测试。"""
    for space in session.scalars(
        select(SiteSpace).where(
            SiteSpace.org_id == org_id,
            SiteSpace.site_id == site_id,
        )
    ).all():
        session.delete(space)
    session.flush()


CSV_HEADER = (
    "slug",
    "name",
    "space_type",
    "floor_label",
    "area_sqm",
    "capacity_min",
    "capacity_max",
    "sort_order",
    "facilities",
    "gallery",
)


def main(argv: list[str] | None = None) -> int:
    """命令行入口：建库并播种，可选打印 CSV 行。"""
    parser = argparse.ArgumentParser(description="写入六个虚构空间及其设施与图集")
    parser.add_argument("--dsn", default=None, help="数据库连接串，缺省读 DATABASE_URL")
    parser.add_argument("--reset", action="store_true", help="先清空该租户范围再写入")
    parser.add_argument("--print-csv", action="store_true", help="输出 CSV 行，便于留存证据")
    args = parser.parse_args(argv)

    engine = create_db_engine(args.dsn or database_url())
    factory = session_factory(engine)
    try:
        with session_scope(factory) as session:
            report = seed(session, reset=args.reset)
    finally:
        engine.dispose()

    print("SEED org={0} site={1}".format(SEED_ORG_ID, SEED_SITE_ID))
    print(
        "SEED total spaces={0} facilities={1} gallery={2} skipped={3}".format(
            report.spaces, report.facilities, report.gallery, report.skipped
        )
    )
    if args.print_csv:
        print(",".join(CSV_HEADER))
        for row in report.rows:
            print(",".join(row[key] for key in CSV_HEADER))
    print("SEED EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
