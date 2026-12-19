"""PostgreSQL 16 真机取证：专用 schema 内实跑 Alembic CLI、目录快照与约束探针。

连接串只从环境变量 DATABASE_URL 读取，本脚本不打印连接串。
用法：
    python scripts/pg16_verify.py --out docs/evidence/pg16
脚本新建 r3041_verify_<随机> 专用 schema，结束（含失败）时 DROP SCHEMA ... CASCADE。
"""
from __future__ import annotations

import argparse
import os
import secrets
import subprocess
import sys
import uuid
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import sqlalchemy as sa

from app.config import ENV_DATABASE_SCHEMA
from app.db import create_db_engine
from app.enums import FacilityCode, SpaceStatus, SpaceType, enum_values
from app.seed import SEED_OPERATOR_ID, SEED_ORG_ID, SEED_SITE_ID

REVISION = "2b7f1c9d4e03"
EXPECTED_TABLES = {"site_space", "site_space_facility", "site_space_gallery"}
EXPECTED_CHECKS = {
    "ck_site_space_area_sqm_non_negative",
    "ck_site_space_capacity_range",
    "ck_site_space_capacity_min_non_negative",
    "ck_site_space_summary_length",
    "ck_site_space_sort_order_non_negative",
    "ck_site_space_space_type_enum",
    "ck_site_space_space_status_enum",
    "ck_site_space_facility_facility_code_enum",
    "ck_site_space_gallery_sort_order_non_negative",
}
EXPECTED_UNIQUES = {
    "uq_site_space_org_site_slug",
    "uq_site_space_facility_space_code",
    "uq_site_space_gallery_space_media",
}
EXPECTED_PRIMARY_KEYS = {"pk_site_space", "pk_site_space_facility", "pk_site_space_gallery"}
SCHEMA_PREFIX = "r3041_verify_"

SPACE_FULL_INSERT = sa.text(
    "insert into site_space (id, org_id, site_id, created_by, slug, name, floor_label, area_sqm, "
    "capacity_min, capacity_max, space_type, summary, description, sort_order, status) "
    "values (cast(:id as uuid), cast(:org_id as uuid), cast(:site_id as uuid), cast(:created_by as uuid), "
    ":slug, :name, :floor_label, :area_sqm, :capacity_min, :capacity_max, :space_type, :summary, "
    ":description, :sort_order, :status)"
)
SPACE_DEFAULT_INSERT = sa.text(
    "insert into site_space (id, org_id, site_id, created_by, slug, name, floor_label, area_sqm, "
    "capacity_max, space_type, summary, description) "
    "values (cast(:id as uuid), cast(:org_id as uuid), cast(:site_id as uuid), cast(:created_by as uuid), "
    ":slug, :name, :floor_label, :area_sqm, :capacity_max, :space_type, :summary, :description) "
    "returning id"
)
FACILITY_INSERT = sa.text(
    "insert into site_space_facility (id, org_id, site_id, created_by, space_id, facility_code) "
    "values (cast(:id as uuid), cast(:org_id as uuid), cast(:site_id as uuid), cast(:created_by as uuid), "
    "cast(:space_id as uuid), :facility_code)"
)
GALLERY_INSERT = sa.text(
    "insert into site_space_gallery (id, org_id, site_id, created_by, space_id, media_id, sort_order) "
    "values (cast(:id as uuid), cast(:org_id as uuid), cast(:site_id as uuid), cast(:created_by as uuid), "
    "cast(:space_id as uuid), cast(:media_id as uuid), :sort_order)"
)


def _write(outdir: Path, filename: str, lines: list[str]) -> None:
    (outdir / filename).write_text("\n".join(lines).rstrip() + "\n", encoding="utf-8")


def _space_payload(**overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "org_id": str(SEED_ORG_ID),
        "site_id": str(SEED_SITE_ID),
        "created_by": str(SEED_OPERATOR_ID),
        "slug": "pg16-" + uuid.uuid4().hex[:10],
        "name": "PG16 实测空间",
        "floor_label": "8F",
        "area_sqm": 60,
        "capacity_min": 1,
        "capacity_max": 6,
        "space_type": "open_desk",
        "summary": "PG16 实测摘要",
        "description": "<p>PG16 实测正文</p>",
        "sort_order": 10,
        "status": "published",
    }
    values.update(overrides)
    return values


def _facility_payload(space_id: str, **overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "org_id": str(SEED_ORG_ID),
        "site_id": str(SEED_SITE_ID),
        "created_by": str(SEED_OPERATOR_ID),
        "space_id": space_id,
        "facility_code": "wifi",
    }
    values.update(overrides)
    return values


def _gallery_payload(space_id: str, **overrides: object) -> dict[str, object]:
    values: dict[str, object] = {
        "id": str(uuid.uuid4()),
        "org_id": str(SEED_ORG_ID),
        "site_id": str(SEED_SITE_ID),
        "created_by": str(SEED_OPERATOR_ID),
        "space_id": space_id,
        "media_id": str(uuid.uuid4()),
        "sort_order": 0,
    }
    values.update(overrides)
    return values


def _server_snapshot(admin_engine: sa.Engine, engine: sa.Engine, schema: str) -> list[str]:
    with admin_engine.connect() as connection:
        version = str(connection.execute(sa.text("select version()")).scalar_one())
        server_version_num = str(connection.execute(sa.text("show server_version_num")).scalar_one())
    with engine.connect() as connection:
        current_schema = str(connection.execute(sa.text("select current_schema()")).scalar_one())
        search_path = str(connection.execute(sa.text("show search_path")).scalar_one())
    if not version.startswith("PostgreSQL 16."):
        raise RuntimeError("target server is not PostgreSQL 16")
    if current_schema != schema:
        raise RuntimeError(f"current_schema mismatch: {current_schema} != {schema}")
    return [
        "DATABASE SERVER VERSION (raw output of select version())",
        version,
        "",
        "show server_version_num",
        server_version_num,
        "",
        "current_schema()",
        current_schema,
        "",
        "show search_path",
        search_path,
    ]


def _alembic_env(schema: str) -> dict[str, str]:
    env = os.environ.copy()
    env[ENV_DATABASE_SCHEMA] = schema
    env["PYTHONUTF8"] = "1"
    return env


def _run_alembic(args: list[str], env: dict[str, str]) -> tuple[int, str]:
    completed = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
        check=False,
    )
    return completed.returncode, (completed.stdout or "").rstrip("\n")


def _db_state(dsn: str) -> tuple[list[str], list[str]]:
    engine = create_db_engine(dsn)
    try:
        tables = sorted(sa.inspect(engine).get_table_names())
        revisions: list[str] = []
        if "alembic_version" in tables:
            with engine.connect() as connection:
                revisions = [
                    str(value)
                    for value in connection.execute(
                        sa.text("select version_num from alembic_version")
                    ).scalars().all()
                ]
        return tables, revisions
    finally:
        engine.dispose()


def _alembic_roundtrip(dsn: str, env: dict[str, str]) -> list[str]:
    lines: list[str] = []
    steps = [
        ("upgrade head", ["upgrade", "head"], "upgrade"),
        ("downgrade base", ["downgrade", "base"], "downgrade"),
        ("upgrade head again", ["upgrade", "head"], "upgrade"),
    ]
    for _title, args, kind in steps:
        lines.append("$ python -m alembic " + " ".join(args))
        code, output = _run_alembic(args, env)
        if output:
            lines.append(output)
        lines.append(f"EXIT={code}")
        tables, revisions = _db_state(dsn)
        lines.append("TABLES " + " ".join(tables))
        lines.append("REVISION " + (" ".join(revisions) if revisions else "<none>"))
        lines.append("")
        if code != 0:
            raise RuntimeError(f"alembic {' '.join(args)} failed with exit {code}")
        if kind == "upgrade":
            if set(tables) != EXPECTED_TABLES | {"alembic_version"} or revisions != [REVISION]:
                raise RuntimeError(f"unexpected state after upgrade: {tables} {revisions}")
        else:
            if tables != ["alembic_version"] or revisions:
                raise RuntimeError(f"unexpected state after downgrade: {tables} {revisions}")

    lines.append("$ python -m alembic check")
    code, output = _run_alembic(["check"], env)
    if output:
        lines.append(output)
    lines.append(f"EXIT={code}")
    lines.append("")
    if code != 0:
        raise RuntimeError(f"alembic check failed with exit {code}")
    if "No new upgrade operations detected." not in output:
        raise RuntimeError("alembic check did not report no new upgrade operations")
    lines.append("ROUNDTRIP_AND_CHECK=PASS")
    return lines


def _schema_catalog(engine: sa.Engine) -> list[str]:
    with engine.connect() as connection:
        columns = connection.execute(
            sa.text(
                "select table_name, column_name, data_type, udt_name, is_nullable, "
                "coalesce(character_maximum_length::text, '-') as max_length, "
                "coalesce(column_default, '-') as column_default "
                "from information_schema.columns where table_schema = current_schema() "
                "order by table_name, ordinal_position"
            )
        ).mappings().all()
        constraints = connection.execute(
            sa.text(
                "select t.relname as table_name, c.conname, c.contype, "
                "pg_get_constraintdef(c.oid) as definition "
                "from pg_constraint c join pg_class t on t.oid = c.conrelid "
                "join pg_namespace n on n.oid = t.relnamespace "
                "where n.nspname = current_schema() order by t.relname, c.contype, c.conname"
            )
        ).mappings().all()
        indexes = connection.execute(
            sa.text(
                "select tablename, indexname, indexdef from pg_indexes "
                "where schemaname = current_schema() order by tablename, indexname"
            )
        ).mappings().all()

    # 目录只统计三张业务表；Alembic 自带的 alembic_version 及其主键不计入。
    columns = [row for row in columns if row["table_name"] in EXPECTED_TABLES]
    constraints = [row for row in constraints if row["table_name"] in EXPECTED_TABLES]
    indexes = [row for row in indexes if row["tablename"] in EXPECTED_TABLES]

    columns_by_key = {(row["table_name"], row["column_name"]): row for row in columns}
    for table_name in sorted(EXPECTED_TABLES):
        for column_name in ("id", "org_id", "site_id", "created_by"):
            row = columns_by_key[(table_name, column_name)]
            assert row["data_type"] == "uuid", f"{table_name}.{column_name}: {row['data_type']}"
        for column_name in ("created_at", "updated_at"):
            row = columns_by_key[(table_name, column_name)]
            assert row["data_type"] == "timestamp with time zone", row
            assert row["column_default"] == "now()", row
            assert row["is_nullable"] == "NO", row
        deleted = columns_by_key[(table_name, "deleted_at")]
        assert deleted["data_type"] == "timestamp with time zone", deleted
        assert deleted["column_default"] == "-", deleted
        assert deleted["is_nullable"] == "YES", deleted

    summary = columns_by_key[("site_space", "summary")]
    assert summary["data_type"] == "character varying", summary
    assert summary["max_length"] == "80", summary
    assert columns_by_key[("site_space", "capacity_min")]["column_default"] == "1"
    assert columns_by_key[("site_space", "sort_order")]["column_default"] == "0"
    assert "draft" in columns_by_key[("site_space", "status")]["column_default"]
    assert columns_by_key[("site_space", "capacity_max")]["column_default"] == "-"

    checks = [row for row in constraints if row["contype"] == "c"]
    check_by_name = {row["conname"]: row["definition"] for row in checks}
    assert set(check_by_name) == EXPECTED_CHECKS, sorted(check_by_name)
    assert "capacity_min <= capacity_max" in check_by_name["ck_site_space_capacity_range"]
    assert "capacity_min >= 0" in check_by_name["ck_site_space_capacity_min_non_negative"]
    assert "area_sqm >= 0" in check_by_name["ck_site_space_area_sqm_non_negative"]
    assert "sort_order >= 0" in check_by_name["ck_site_space_sort_order_non_negative"]
    summary_check = check_by_name["ck_site_space_summary_length"]
    assert "summary" in summary_check and "<= 80" in summary_check
    for value in enum_values(SpaceType):
        assert f"'{value}'" in check_by_name["ck_site_space_space_type_enum"]
    for value in enum_values(SpaceStatus):
        assert f"'{value}'" in check_by_name["ck_site_space_space_status_enum"]
    for value in enum_values(FacilityCode):
        assert f"'{value}'" in check_by_name["ck_site_space_facility_facility_code_enum"]
    gallery_check = check_by_name["ck_site_space_gallery_sort_order_non_negative"]
    assert "sort_order >= 0" in gallery_check

    unique_names = {row["conname"] for row in constraints if row["contype"] == "u"}
    assert unique_names == EXPECTED_UNIQUES, sorted(unique_names)
    primary_names = {row["conname"] for row in constraints if row["contype"] == "p"}
    assert primary_names == EXPECTED_PRIMARY_KEYS, sorted(primary_names)
    foreign_keys = [row for row in constraints if row["contype"] == "f"]
    assert len(foreign_keys) == 2
    assert all("ON DELETE CASCADE" in row["definition"] for row in foreign_keys)
    index_names = {row["indexname"] for row in indexes}
    assert "ix_site_space_listing" in index_names
    assert "ix_site_space_gallery_space_sort" in index_names

    lines = ["SCHEMA CATALOG (information_schema.columns, pg_constraint, pg_indexes; current_schema() scope)", ""]
    lines.append("COLUMNS")
    for row in columns:
        lines.append(
            f"COLUMN {row['table_name']}.{row['column_name']} data_type={row['data_type']} "
            f"udt={row['udt_name']} nullable={row['is_nullable']} max_length={row['max_length']} "
            f"default={row['column_default']}"
        )
    lines.append("")
    lines.append("CONSTRAINTS")
    for row in constraints:
        lines.append(
            f"CONSTRAINT {row['table_name']}.{row['conname']} type={row['contype']} "
            f"definition={row['definition']}"
        )
    lines.append("")
    lines.append("INDEXES")
    for row in indexes:
        lines.append(f"INDEX {row['tablename']}.{row['indexname']} definition={row['indexdef']}")
    lines.append("")
    space_checks = [
        row["conname"] for row in checks if row["conname"].startswith("ck_site_space_")
        and not row["conname"].startswith("ck_site_space_facility_")
        and not row["conname"].startswith("ck_site_space_gallery_")
    ]
    lines.append(
        f"CATALOG_SUMMARY tables={len(EXPECTED_TABLES)} checks={len(checks)} "
        f"space_checks={len(space_checks)} unique={len(unique_names)} "
        f"primary_keys={len(primary_names)} foreign_keys={len(foreign_keys)} "
        f"indexes={len(indexes)}"
    )
    lines.append("CATALOG_ASSERTIONS=PASS")
    return lines


def _probe_defaults(engine: sa.Engine) -> tuple[list[str], str]:
    space_id = uuid.uuid4()
    params: dict[str, object] = {
        "id": str(space_id),
        "org_id": str(SEED_ORG_ID),
        "site_id": str(SEED_SITE_ID),
        "created_by": str(SEED_OPERATOR_ID),
        "slug": "pg16-defaults",
        "name": "PG16 默认值实测",
        "floor_label": "8F",
        "area_sqm": 20,
        "capacity_max": 4,
        "space_type": "lounge",
        "summary": "PG16 默认值实测摘要",
        "description": "<p>PG16 默认值实测</p>",
    }
    with engine.begin() as connection:
        returned = connection.execute(SPACE_DEFAULT_INSERT, params).scalar_one()
        row = connection.execute(
            sa.text(
                "select pg_typeof(id)::text as id_type, pg_typeof(created_at)::text as created_at_type, "
                "pg_typeof(updated_at)::text as updated_at_type, pg_typeof(deleted_at)::text as deleted_at_type, "
                "capacity_min, sort_order, status, created_at is not null as created_at_not_null, "
                "updated_at is not null as updated_at_not_null, deleted_at is null as deleted_at_is_null, "
                "created_at = now() as created_at_equals_now, updated_at = now() as updated_at_equals_now, "
                "created_at = updated_at as created_at_equals_updated_at "
                "from site_space where id = cast(:id as uuid)"
            ),
            {"id": str(space_id)},
        ).mappings().one()
    returned_match = str(returned) == str(space_id)
    assert returned_match
    assert row["id_type"] == "uuid", row
    for key in ("created_at_type", "updated_at_type", "deleted_at_type"):
        assert row[key] == "timestamp with time zone", row
    assert row["capacity_min"] == 1, row
    assert row["sort_order"] == 0, row
    assert row["status"] == "draft", row
    assert row["created_at_not_null"] and row["updated_at_not_null"] and row["deleted_at_is_null"], row
    assert row["created_at_equals_now"] and row["updated_at_equals_now"], row
    assert row["created_at_equals_updated_at"], row
    lines = [
        "DEFAULT VALUE PROBE (raw SQL insert omitting capacity_min, sort_order, status, timestamps)",
        f"RETURNING id matches generated UUID: {returned_match}",
        f"TYPES id={row['id_type']} created_at={row['created_at_type']} "
        f"updated_at={row['updated_at_type']} deleted_at={row['deleted_at_type']}",
        f"DEFAULTS capacity_min={row['capacity_min']} sort_order={row['sort_order']} status={row['status']}",
        f"TIMESTAMPS created_at_not_null={row['created_at_not_null']} "
        f"updated_at_not_null={row['updated_at_not_null']} deleted_at_is_null={row['deleted_at_is_null']} "
        f"created_at_equals_now={row['created_at_equals_now']} updated_at_equals_now={row['updated_at_equals_now']} "
        f"created_at_equals_updated_at={row['created_at_equals_updated_at']}",
        "DEFAULT_PROBE=PASS",
    ]
    return lines, str(space_id)


def _probe_constraint_rejections(engine: sa.Engine, parent_id: str) -> list[str]:
    cases: list[tuple[str, sa.sql.expression.TextClause, dict[str, object]]] = [
        (
            "ck_site_space_capacity_range",
            SPACE_FULL_INSERT,
            _space_payload(capacity_min=9, capacity_max=3),
        ),
        (
            "ck_site_space_capacity_min_non_negative",
            SPACE_FULL_INSERT,
            _space_payload(capacity_min=-1, capacity_max=5),
        ),
        (
            "ck_site_space_area_sqm_non_negative",
            SPACE_FULL_INSERT,
            _space_payload(area_sqm=-1),
        ),
        (
            "ck_site_space_sort_order_non_negative",
            SPACE_FULL_INSERT,
            _space_payload(sort_order=-1),
        ),
        (
            "ck_site_space_summary_length",
            SPACE_FULL_INSERT,
            _space_payload(summary="摘" * 81),
        ),
        (
            "ck_site_space_space_type_enum",
            SPACE_FULL_INSERT,
            _space_payload(space_type="rooftop_terrace"),
        ),
        (
            "ck_site_space_space_status_enum",
            SPACE_FULL_INSERT,
            _space_payload(status="hidden"),
        ),
        (
            "ck_site_space_facility_facility_code_enum",
            FACILITY_INSERT,
            _facility_payload(parent_id, facility_code="sauna"),
        ),
        (
            "ck_site_space_gallery_sort_order_non_negative",
            GALLERY_INSERT,
            _gallery_payload(parent_id, sort_order=-1),
        ),
    ]
    lines = [
        "CONSTRAINT BEHAVIOR PROBES (raw SQL; each rejected statement runs in its own rolled-back transaction)",
        "NOTE ck_site_space_summary_length is cataloged; PostgreSQL VARCHAR(80) may reject with SQLSTATE 22001 before the CHECK is evaluated (SQLite relies on the CHECK).",
        "",
    ]
    check_violations = 0
    varchar_rejections = 0
    for expected, statement, params in cases:
        try:
            with engine.begin() as connection:
                connection.execute(statement, params)
        except (sa.exc.IntegrityError, sa.exc.DataError) as exc:
            original = exc.orig
            sqlstate = getattr(original, "sqlstate", None)
            constraint = getattr(getattr(original, "diag", None), "constraint_name", None)
            if expected == "ck_site_space_summary_length":
                named_check = sqlstate == "23514" and constraint == expected
                varchar_limit = sqlstate == "22001" and "character varying(80)" in str(original)
                ok = named_check or varchar_limit
                mechanism = expected if named_check else "VARCHAR(80)"
                check_violations += int(named_check)
                varchar_rejections += int(varchar_limit)
                lines.append(
                    f"REJECT expected={expected} sqlstate={sqlstate} constraint={constraint} "
                    f"mechanism={mechanism} result={'PASS' if ok else 'FAIL'}"
                )
            else:
                ok = sqlstate == "23514" and constraint == expected
                check_violations += int(ok)
                lines.append(
                    f"REJECT expected={expected} sqlstate={sqlstate} constraint={constraint} "
                    f"mechanism=CHECK result={'PASS' if ok else 'FAIL'}"
                )
            if not ok:
                raise AssertionError(f"unexpected rejection for {expected}: sqlstate={sqlstate} constraint={constraint}")
        else:
            raise AssertionError(f"expected {expected} to reject the insert")

    lines.append("")
    with engine.begin() as connection:
        connection.execute(
            SPACE_FULL_INSERT,
            _space_payload(slug="pg16-control-equal", capacity_min=6, capacity_max=6),
        )
    lines.append("ACCEPT ck_site_space_capacity_range boundary capacity_min=capacity_max=6 result=PASS")
    with engine.begin() as connection:
        connection.execute(
            SPACE_FULL_INSERT,
            _space_payload(slug="pg16-control-summary", summary="摘" * 80),
        )
    lines.append("ACCEPT ck_site_space_summary_length boundary 80 chars result=PASS")
    lines.append(
        f"CHECK_PROBES rejected={len(cases)} named_check_violations={check_violations} "
        f"varchar_length_rejections={varchar_rejections} controls=2 RESULT=PASS"
    )
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="PostgreSQL 16 专用 schema 实测取证")
    parser.add_argument("--out", default="docs/evidence/pg16", help="日志输出目录")
    args = parser.parse_args(argv)

    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        print("ERROR DATABASE_URL is empty", file=sys.stderr)
        return 2
    if sa.engine.make_url(dsn).get_backend_name() != "postgresql":
        print("ERROR DATABASE_URL must point to a PostgreSQL instance", file=sys.stderr)
        return 2

    admin_engine = sa.create_engine(dsn, pool_pre_ping=True)
    with admin_engine.connect() as connection:
        version = str(connection.execute(sa.text("select version()")).scalar_one())
    if not version.startswith("PostgreSQL 16."):
        print("ERROR target server is not PostgreSQL 16", file=sys.stderr)
        admin_engine.dispose()
        return 2

    schema = SCHEMA_PREFIX + secrets.token_hex(4)
    outdir = Path(args.out)
    if not outdir.is_absolute():
        outdir = REPO_ROOT / outdir
    created = False
    try:
        with admin_engine.begin() as connection:
            connection.execute(sa.text(f'CREATE SCHEMA "{schema}"'))
        created = True
        os.environ[ENV_DATABASE_SCHEMA] = schema

        engine = create_db_engine(dsn)
        try:
            server_lines = _server_snapshot(admin_engine, engine, schema)
        finally:
            engine.dispose()

        roundtrip_lines = _alembic_roundtrip(dsn, _alembic_env(schema))

        engine = create_db_engine(dsn)
        try:
            catalog_lines = _schema_catalog(engine)
            default_lines, parent_id = _probe_defaults(engine)
            rejection_lines = _probe_constraint_rejections(engine, parent_id)
        finally:
            engine.dispose()

        outdir.mkdir(parents=True, exist_ok=True)
        _write(outdir, "00-server-version.log", server_lines)
        _write(outdir, "01-alembic-roundtrip.log", roundtrip_lines)
        _write(outdir, "02-schema-catalog.log", catalog_lines)
        _write(outdir, "03-constraint-behavior.log", default_lines + [""] + rejection_lines)
    finally:
        if created:
            with admin_engine.begin() as connection:
                connection.execute(sa.text(f'DROP SCHEMA IF EXISTS "{schema}" CASCADE'))
            with admin_engine.connect() as connection:
                remaining = int(
                    connection.execute(
                        sa.text("select count(*) from pg_namespace where nspname = :name"),
                        {"name": schema},
                    ).scalar_one()
                )
            print(f"SCHEMA_DROPPED {schema} remaining={remaining}")
            admin_engine.dispose()
            if remaining:
                raise RuntimeError(f"dedicated schema was not removed: {schema}")
        else:
            admin_engine.dispose()

    print(
        f"PG16 VERIFY PASS version={version.split(' on ')[0]} schema={schema} "
        f"alembic=upgrade,downgrade,upgrade,check checks_cataloged=9 named_check_rejections=8 "
        f"varchar_length_rejections=1 result=PASS"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
