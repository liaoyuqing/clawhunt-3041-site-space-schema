"""接口冒烟取证：逐条打印断言结果，失败即非零退出。"""

from __future__ import annotations

import argparse
import re
import sys
import uuid
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient


REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.api import create_app
from app.db import create_db_engine, session_factory, session_scope
from app.seed import SEED_ORG_ID, SEED_SITE_ID, seed

PRICE_PATTERN = re.compile(r"(price|amount|fee|cost|currency|charge|deposit)", re.I)


class Reporter:
    """收集断言结果，最后统一给结论。"""

    def __init__(self) -> None:
        self.failed = 0

    def check(self, name: str, passed: bool, detail: str = "") -> None:
        status = "PASS" if passed else "FAIL"
        if not passed:
            self.failed += 1
        print(("CHECK " + status + " " + name + " " + detail).rstrip())


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="只读接口冒烟")
    parser.add_argument("--db", default="var/api_smoke.db")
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

    headers = {"X-Org-Id": str(SEED_ORG_ID), "X-Site-Id": str(SEED_SITE_ID)}
    reporter = Reporter()
    with TestClient(create_app(engine)) as client:
        health = client.get("/healthz")
        reporter.check("healthz", health.status_code == 200, "status=" + str(health.status_code))

        listing = client.get("/api/v1/site-spaces", headers=headers)
        rows = listing.json()
        reporter.check("list status", listing.status_code == 200, "status=" + str(listing.status_code))
        reporter.check("list count", len(rows) == 6, "count=" + str(len(rows)))
        orders = [row["sort_order"] for row in rows]
        reporter.check(
            "list sort_order",
            orders == [10, 20, 30, 40, 50, 60],
            "orders=" + ",".join(str(order) for order in orders),
        )
        types = sorted({row["space_type"] for row in rows})
        reporter.check("list space_type coverage", len(types) == 6, "types=" + ",".join(types))

        detail = client.get("/api/v1/site-spaces/qingyu-open-desk", headers=headers)
        payload = detail.json()
        reporter.check("detail status", detail.status_code == 200, "status=" + str(detail.status_code))
        reporter.check(
            "detail facilities",
            len(payload.get("facilities", [])) == 5,
            "count=" + str(len(payload.get("facilities", []))),
        )
        reporter.check(
            "detail gallery",
            len(payload.get("gallery", [])) == 3,
            "count=" + str(len(payload.get("gallery", []))),
        )
        reporter.check(
            "detail cover media",
            payload.get("cover_media", {}).get("kind") == "image",
            "kind=" + str(payload.get("cover_media", {}).get("kind")),
        )

        missing = client.get("/api/v1/site-spaces")
        reporter.check(
            "missing tenant headers",
            missing.status_code == 422,
            "status=" + str(missing.status_code),
        )
        bad_headers = {"X-Org-Id": "not-a-uuid", "X-Site-Id": str(SEED_SITE_ID)}
        bad = client.get("/api/v1/site-spaces", headers=bad_headers)
        reporter.check("bad tenant header", bad.status_code == 400, "status=" + str(bad.status_code))

        other = client.get(
            "/api/v1/site-spaces",
            headers={"X-Org-Id": str(uuid.uuid4()), "X-Site-Id": str(SEED_SITE_ID)},
        )
        reporter.check("tenant isolation", other.json() == [], "count=" + str(len(other.json())))

        keys: set[str] = set()
        for row in rows:
            keys.update(row)
        keys.update(payload)
        offenders = sorted(key for key in keys if PRICE_PATTERN.search(key))
        reporter.check("no price keys", offenders == [], "offenders=" + ",".join(offenders))

    engine.dispose()
    if reporter.failed:
        print("SMOKE EXIT=1 failed=" + str(reporter.failed))
        return 1
    print("SMOKE EXIT=0")
    return 0


if __name__ == "__main__":
    sys.exit(main())