"""状态矩阵取证：逐项核对本单范围的状态，输出机器可读行。"""

from __future__ import annotations

import argparse
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import sqlalchemy as sa
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api import create_app
from app.db import create_db_engine, session_factory, session_scope
from app.enums import FacilityCode, SpaceType, enum_values
from app.models import SiteSpace, SiteSpaceFacility, SiteSpaceGallery
from app.repositories import list_published_spaces, soft_delete_space
from app.seed import SEED_ORG_ID, SEED_SITE_ID, seed

BUSINESS_FIELDS = ("id", "org_id", "site_id", "created_at", "created_by", "updated_at", "deleted_at")
TABLES = ("site_space", "site_space_facility", "site_space_gallery")
CHILD_TABLES = ("site_space_facility", "site_space_gallery")


class Matrix:
    """状态矩阵：每行固定字段，便于脚本比对。"""

    def __init__(self) -> None:
        self.failed = 0

    def row(self, item: str, expected: str, actual: str, evidence: str) -> None:
        status = "PASS" if expected == actual else "FAIL"
        if status == "FAIL":
            self.failed += 1
        print("AC=" + item + " | EXPECTED=" + expected + " | ACTUAL=" + actual + " | EVIDENCE=" + evidence + " | STATUS=" + status)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="状态矩阵取证")
    parser.add_argument("--db", default="var/ac_states.db")
    args = parser.parse_args(argv)

    path = (REPO_ROOT / args.db).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    url = "sqlite+pysqlite:///" + path.as_posix()

    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    command.upgrade(config, "head")

    engine = create_db_engine(url)
    factory = session_factory(engine)
    with session_scope(factory) as db_session:
        seed(db_session, reset=True)

    matrix = Matrix()
    inspector = sa.inspect(engine)
    present = sorted(name for name in inspector.get_table_names() if name in TABLES)
    matrix.row("S1", "3", str(len(present)), "docs/evidence/03-schema-sqlite.sql")

    found = 0
    for table in TABLES:
        columns = {column["name"] for column in inspector.get_columns(table)}
        found += len([name for name in BUSINESS_FIELDS if name in columns])
    matrix.row("S2", "21", str(found), "docs/evidence/03-schema-sqlite.sql")

    with session_scope(factory) as db_session:
        space = SiteSpace(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_ORG_ID,
            slug="matrix-capacity",
            name="容量越界用例",
            floor_label="9F",
            area_sqm=30,
            capacity_min=9,
            capacity_max=3,
            space_type=SpaceType.MEETING_ROOM,
            summary="容量越界用例摘要",
            description="<p>容量越界用例</p>",
        )
        db_session.add(space)
        rejected = "no"
        try:
            db_session.flush()
        except IntegrityError:
            rejected = "yes"
        db_session.rollback()
    matrix.row("S3", "yes", rejected, "docs/evidence/02-pytest.log")

    rejected = "no"
    try:
        SiteSpace(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_ORG_ID,
            slug="matrix-summary",
            name="摘要越界用例",
            floor_label="9F",
            area_sqm=30,
            capacity_min=1,
            capacity_max=4,
            space_type=SpaceType.LOUNGE,
            summary="摘" * 81,
            description="<p>摘要越界用例</p>",
        )
    except ValueError:
        rejected = "yes"
    matrix.row("S4", "yes", rejected, "tests/test_constraints.py")

    with session_scope(factory) as db_session:
        rejected = "no"
        try:
            db_session.execute(
                sa.text(
                    "insert into site_space (id, org_id, site_id, created_by, slug, name, floor_label, "
                    "area_sqm, capacity_max, space_type, summary, description, status) values "
                    "(:id, :org, :site, :by, :slug, :name, :floor, :area, :cap, :type, :summary, :desc, :status)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": str(SEED_ORG_ID),
                    "site": str(SEED_SITE_ID),
                    "by": str(SEED_ORG_ID),
                    "slug": "matrix-type",
                    "name": "业态越界用例",
                    "floor": "9F",
                    "area": 20,
                    "cap": 4,
                    "type": "rooftop_terrace",
                    "summary": "业态越界用例摘要",
                    "desc": "<p>业态越界用例</p>",
                    "status": "published",
                },
            )
        except IntegrityError:
            rejected = "yes"
        db_session.rollback()
    matrix.row("S5", "yes", rejected, "tests/test_constraints.py")

    with session_scope(factory) as db_session:
        space = SiteSpace(
            org_id=SEED_ORG_ID,
            site_id=SEED_SITE_ID,
            created_by=SEED_ORG_ID,
            slug="matrix-facility",
            name="设施越界用例",
            floor_label="9F",
            area_sqm=20,
            capacity_min=1,
            capacity_max=4,
            space_type=SpaceType.LOUNGE,
            summary="设施越界用例摘要",
            description="<p>设施越界用例</p>",
        )
        db_session.add(space)
        db_session.flush()
        rejected = "no"
        try:
            db_session.execute(
                sa.text(
                    "insert into site_space_facility (id, org_id, site_id, created_by, space_id, facility_code) "
                    "values (:id, :org, :site, :by, :space, :code)"
                ),
                {
                    "id": str(uuid.uuid4()),
                    "org": str(SEED_ORG_ID),
                    "site": str(SEED_SITE_ID),
                    "by": str(SEED_ORG_ID),
                    "space": str(space.id),
                    "code": "sauna",
                },
            )
        except IntegrityError:
            rejected = "yes"
        db_session.rollback()
    matrix.row("S6", "yes", rejected, "tests/test_constraints.py")

    command.downgrade(config, "base")
    command.upgrade(config, "head")
    after = sorted(name for name in sa.inspect(engine).get_table_names() if name in TABLES)
    matrix.row("S7", "3", str(len(after)), "docs/evidence/01-migration-roundtrip.log")

    with session_scope(factory) as db_session:
        seed(db_session, reset=True)
        spaces = db_session.scalar(select(func.count(SiteSpace.id)))
        types = db_session.scalar(select(func.count(func.distinct(SiteSpace.space_type))))
        facilities = db_session.scalar(select(func.count(SiteSpaceFacility.id)))
        codes = db_session.scalar(select(func.count(func.distinct(SiteSpaceFacility.facility_code))))
        gallery = db_session.scalar(select(func.count(SiteSpaceGallery.id)))
    matrix.row("S8", "6/6", str(spaces) + "/" + str(types), "docs/evidence/05-seed.csv")
    matrix.row("S9", "25/" + str(len(enum_values(FacilityCode))), str(facilities) + "/" + str(codes), "docs/evidence/05-seed.csv")
    matrix.row("S10", "19", str(gallery), "docs/evidence/05-seed.csv")

    price_columns = 0
    for table in TABLES:
        for column in inspector.get_columns(table):
            if any(word in column["name"].lower() for word in ("price", "amount", "fee", "cost")):
                price_columns += 1
    matrix.row("S11", "0", str(price_columns), "docs/evidence/03-schema-sqlite.sql")

    headers = {"X-Org-Id": str(SEED_ORG_ID), "X-Site-Id": str(SEED_SITE_ID)}
    with TestClient(create_app(engine)) as client:
        listing = client.get("/api/v1/site-spaces", headers=headers)
        detail = client.get("/api/v1/site-spaces/qingyu-open-desk", headers=headers)
        matrix.row(
            "S12",
            "200/6/200",
            str(listing.status_code) + "/" + str(len(listing.json())) + "/" + str(detail.status_code),
            "docs/evidence/06-api-smoke.log",
        )

    with session_scope(factory) as db_session:
        space = db_session.scalars(select(SiteSpace).where(SiteSpace.slug == "yunqi-lounge")).one()
        soft_delete_space(db_session, space)
    with session_scope(factory) as db_session:
        visible = len(list_published_spaces(db_session, org_id=SEED_ORG_ID, site_id=SEED_SITE_ID))
    matrix.row("S13", "5", str(visible), "tests/test_constraints.py")

    matrix.row("S14", "6/12", str(len(enum_values(SpaceType))) + "/" + str(len(enum_values(FacilityCode))), "app/enums.py")

    engine.dispose()
    if matrix.failed:
        print("AC EXIT=1 failed=" + str(matrix.failed))
        return 1
    print("AC EXIT=0 rows=14")
    return 0


if __name__ == "__main__":
    sys.exit(main())
