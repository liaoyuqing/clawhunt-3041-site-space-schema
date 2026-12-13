"""迁移往返取证脚本：建库、回退、再建库，逐步打印可核对的行。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import sqlalchemy as sa
from alembic import command
from alembic.config import Config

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


def build_config(url: str) -> Config:
    config = Config(str(REPO_ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(REPO_ROOT / "migrations"))
    config.set_main_option("sqlalchemy.url", url)
    return config


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="验证迁移可逆")
    parser.add_argument("--db", default="var/migration_check.db", help="取证用数据库文件")
    args = parser.parse_args(argv)

    path = (REPO_ROOT / args.db).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        path.unlink()
    url = "sqlite+pysqlite:///" + path.as_posix()
    config = build_config(url)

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

    print("MIGRATION EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
