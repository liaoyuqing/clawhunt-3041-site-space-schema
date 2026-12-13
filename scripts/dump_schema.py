"""导出三表建表语句：SQLite 实库取自库内元数据，PostgreSQL 走方言编译。"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from app.db import create_db_engine
from app.models import Base

SQLITE_QUERY = (
    "select name, sql from sqlite_master where type = 'table' "
    "and name not like 'sqlite_%' order by name"
)


def single_line(statement: str) -> str:
    return " ".join(statement.split())


def sqlite_ddl(db_path: Path) -> list[str]:
    url = "sqlite+pysqlite:///" + db_path.as_posix()
    engine = create_db_engine(url)
    try:
        with engine.connect() as connection:
            rows = connection.execute(sa.text(SQLITE_QUERY)).all()
    finally:
        engine.dispose()
    return ["-- table " + name + "\n" + single_line(statement) for name, statement in rows]


def postgres_ddl() -> list[str]:
    dialect = postgresql.dialect()
    blocks: list[str] = []
    for table in Base.metadata.sorted_tables:
        body = str(CreateTable(table).compile(dialect=dialect)).strip().rstrip(";")
        blocks.append("-- table " + table.name + "\n" + single_line(body) + ";")
    return blocks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="导出建表语句")
    parser.add_argument("--dialect", choices=["sqlite", "postgres"], default="sqlite")
    parser.add_argument("--db", default="var/migration_check.db")
    args = parser.parse_args(argv)

    db_path = (REPO_ROOT / args.db).resolve()
    if args.dialect == "sqlite":
        if not db_path.exists():
            print("SCHEMA ERROR 取证库不存在，请先运行 scripts/check_migration.py")
            return 1
        blocks = sqlite_ddl(db_path)
    else:
        blocks = postgres_ddl()

    for block in blocks:
        print(block)

    print("SCHEMA TABLES=" + str(len(blocks)) + " DIALECT=" + args.dialect + " EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())
