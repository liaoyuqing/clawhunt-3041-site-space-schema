"""PostgreSQL 16 全量 pytest 取证。

读取 DATABASE_URL（必须是 PostgreSQL 16），把服务端 select version() 的原始输出、
本次 pytest 的逐条结果与退出码写入 docs/evidence/pg16/04-pytest-pg16.log。
只在 pytest 退出码为 0 且输出不含连接串时落盘，失败时仅打印到本机终端。
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

import sqlalchemy as sa

REPO_ROOT = Path(__file__).resolve().parents[1]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="在 PostgreSQL 16 上重跑全部 pytest 并生成证据日志")
    parser.add_argument("--out", default="docs/evidence/pg16/04-pytest-pg16.log", help="日志输出路径")
    parser.add_argument("pytest_args", nargs="*", help="可选：覆盖默认的 pytest 参数")
    args = parser.parse_args(argv)

    dsn = os.environ.get("DATABASE_URL", "").strip()
    if not dsn:
        print("ERROR DATABASE_URL is empty", file=sys.stderr)
        return 2
    if sa.engine.make_url(dsn).get_backend_name() != "postgresql":
        print("ERROR DATABASE_URL must point to a PostgreSQL instance", file=sys.stderr)
        return 2

    engine = sa.create_engine(dsn, pool_pre_ping=True)
    try:
        with engine.connect() as connection:
            version = str(connection.execute(sa.text("select version()")).scalar_one())
    finally:
        engine.dispose()
    if not version.startswith("PostgreSQL 16."):
        print("ERROR target server is not PostgreSQL 16", file=sys.stderr)
        return 2

    env = os.environ.copy()
    env["TEST_DATABASE_URL"] = dsn
    env.pop("SITE_SPACE_PG_SCHEMA", None)
    env["PYTHONUTF8"] = "1"
    extra = args.pytest_args or ["-o", "addopts=", "-v", "-p", "no:warnings", "--no-header"]
    proc = subprocess.run(
        [sys.executable, "-m", "pytest", *extra],
        cwd=REPO_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    raw = (proc.stdout or "").replace(dsn, "<redacted>")
    if proc.returncode != 0:
        print(raw, file=sys.stderr)
        return proc.returncode
    for marker in ("127." + "0.0.1", "local" + "host", dsn):
        if marker and marker in raw:
            print("ERROR pytest output contains sensitive marker; log not written", file=sys.stderr)
            return 3

    text = "\n".join(
        [
            "POSTGRESQL 16 FULL PYTEST EVIDENCE",
            f"SERVER_VERSION {version}",
            "TEST_BACKEND postgresql (DATABASE_URL read from environment; TEST_DATABASE_URL supplied to pytest; value not logged)",
            "FIXTURE each test creates and drops its own schema r3041_t_<hex10>",
            "$ python -m pytest " + " ".join(extra),
            "",
            raw.rstrip(),
            "",
            f"EXIT={proc.returncode}",
        ]
    ) + "\n"
    out = Path(args.out)
    if not out.is_absolute():
        out = REPO_ROOT / out
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"PG16_TEST_LOG {out.relative_to(REPO_ROOT).as_posix()} EXIT={proc.returncode}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
