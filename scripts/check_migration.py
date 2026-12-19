"""迁移往返取证：建表、回退、再建表，并运行 Alembic 元数据比对。

默认在临时 SQLite 文件上执行；通过 --dsn-env 指定环境变量且值为 PostgreSQL
连接串时，在该实例已配置的 schema 内执行，不删除任何本地文件。
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

from app.config import alembic_url, database_schema
from app.db import create_db_engine


def table_names(url: str) -> list[str]:
    engine = create_db_engine(url)
    try:
        return sorted(sa.inspect(engine).get_table_names())
    finally:
        engine.dispose()


def current_revision(url: str) -> str:
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            value = connection.execute(sa.text("select version_num from alembic_version")).scalar_one()
        return str(value)
    finally:
        engine.dispose()


def server_version(url: str) -> str:
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            return str(connection.execute(sa.text("select version()")).scalar_one())
    finally:
        engine.dispose()


def build_config(url: str) -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", alembic_url(url))
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="验证迁移可逆")
    parser.add_argument("--db", default="var/migration_check.db", help="取证用数据库文件")
    parser.add_argument(
        "--dsn-env",
        default=None,
        help="读取连接串的环境变量名；设置后不删除本地文件，PG 下在 SITE_SPACE_PG_SCHEMA 指定 schema 执行",
    )
    args = parser.parse_args(argv)

    if args.dsn_env:
        url = os.environ.get(args.dsn_env, "").strip()
        if not url:
            print(f"ERROR environment variable {args.dsn_env} is empty", file=sys.stderr)
            return 2
    else:
        path = (REPO_ROOT / args.db).resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            path.unlink()
        url = "sqlite+pysqlite:///" + path.as_posix()
    config = build_config(url)

    backend = sa.engine.make_url(url).get_backend_name()
    if backend == "postgresql":
        print("SERVER_VERSION " + server_version(url))
        print("SCHEMA " + (database_schema() or "<default>"))

    print("STEP 1 upgrade head")
    command.upgrade(config, "head")
    print("TABLES " + " ".join(table_names(url)))
    print("REVISION " + current_revision(url))

    print("STEP 2 downgrade base")
    command.downgrade(config, "base")
    print("TABLES " + " ".join(table_names(url)))

    print("STEP 3 upgrade head again")
    command.upgrade(config, "head")
    print("TABLES " + " ".join(table_names(url)))
    print("REVISION " + current_revision(url))

    print("STEP 4 alembic check")
    command.check(config)

    print("MIGRATION EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
