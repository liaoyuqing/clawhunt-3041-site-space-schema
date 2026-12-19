# 需求要点 × 产物 × 证据 对照表（工单 3041）

左侧为本单范围内的每一条要求，中间是落地产物，右侧是可复现的证据文件与机读状态行。旧状态行取自 docs/checks/ac-states.log（SQLite 历史基线），字段固定为 AC、EXPECTED、ACTUAL、EVIDENCE、STATUS；本次返修的 PostgreSQL 16.16 实跑证据在 docs/evidence/pg16/，AC1 的迁移往返、alembic check 无漂移、UUID/TIMESTAMPTZ/now()/CHECK 行为与 73 条用例均以 PG16 日志为准。

| 需求要点 | 产物 | 证据 |
| --- | --- | --- |
| 新建 site_space 表 | app/models/site_space.py、迁移 2b7f1c9d4e03 | docs/evidence/pg16/02-schema-catalog.log 与 04-pytest-pg16.log；历史基线 03-schema-sqlite.sql、ac-states.log 行 S1 |
| 新建 site_space_facility 表 | app/models/site_space_facility.py | 同上，S1 |
| 新建 site_space_gallery 表 | app/models/site_space_gallery.py | 同上，S1 |
| 三表都含统一业务字段 | app/models/base.py 中的 BusinessFieldsMixin | docs/evidence/pg16/02-schema-catalog.log 的 uuid/timestamptz 列；历史基线 ac-states.log 行 S2 实测 21 个字段位 |
| capacity_min 不得大于 capacity_max | 检查约束 ck_site_space_capacity_range | docs/evidence/pg16/03-constraint-behavior.log（23514 且约束名精确匹配）；04-pytest-pg16.log；历史基线 ac-states.log 行 S3 |
| summary 上限 80 字 | 列长 80、检查约束 ck_site_space_summary_length、模型校验器 | docs/evidence/pg16/03-constraint-behavior.log：80 字 ACCEPT，81 字由 VARCHAR(80) 以 SQLSTATE 22001 拒绝（CHECK 已在 02 目录中）；04-pytest-pg16.log；历史基线 ac-states.log 行 S4 |
| space_type 六种取值受控 | app/enums.py 的 SpaceType，落为 VARCHAR(32) 加 CHECK | docs/evidence/pg16/02-schema-catalog.log 的 CHECK 定义；03-constraint-behavior.log 的 23514 拒绝；历史基线 ac-states.log 行 S5 与 S14 |
| facility_code 十二项受控 | app/enums.py 的 FacilityCode | docs/evidence/pg16/03-constraint-behavior.log（越界由命名 CHECK 以 23514 拒绝）；历史基线 ac-states.log 行 S6 与 S9 |
| 迁移可逆 | migrations/versions/2b7f1c9d4e03 的 downgrade | docs/evidence/pg16/01-alembic-roundtrip.log：upgrade head → downgrade base → upgrade head → alembic check 均 EXIT=0，末行 ROUNDTRIP_AND_CHECK=PASS；04-pytest-pg16.log；历史基线 01-migration-roundtrip.log（SQLiteImpl） |
| 种子 6 个空间覆盖 6 种业态 | app/seed.py | docs/evidence/05-seed.csv；ac-states.log 行 S8 |
| 种子设施覆盖十二项编码 | app/seed.py 的 25 行设施 | ac-states.log 行 S9；tests/test_seed.py 覆盖集合断言 |
| 图集数据可用 | app/seed.py 的 19 行图集 | ac-states.log 行 S10 |
| 表中不设价格字段 | 三表列集合、响应模型与 OpenAPI 契约 | docs/evidence/pg16/02-schema-catalog.log 的三表列集合；04-pytest-pg16.log；历史基线 ac-states.log 行 S11、06-api-smoke.log |
| 只读接口可查列表与详情 | app/api.py、app/repositories.py | ac-states.log 行 S12；docs/evidence/06-api-smoke.log 13 项断言全 PASS |
| 软删除后官网不可见 | app/repositories.py 的过滤条件 | ac-states.log 行 S13；tests/test_constraints.py 与 tests/test_api.py |
| 依赖其他工单的接口用桩并写明对接点 | app/media_stub.py 与 README 第六节 | README.md；tests/test_seed.py 校验图注与媒体目录一致 |
| 字段字典交付 | docs/field-dictionary.md | 本目录上级 docs/field-dictionary.md |

## 测试分布（共 73 条，SQLite 与 PostgreSQL 16 各全量通过）

| 文件 | 条数 | 覆盖内容 |
| --- | --- | --- |
| tests/test_schema.py | 12 | 表、列类型、统一字段、枚举 CHECK、命名约束、索引、外键级联 |
| tests/test_constraints.py | 19 | 容量区间、摘要长度、枚举越界、唯一性、外键、数据库级联、软删除可见性 |
| tests/test_models.py | 8 | 主键与时间戳、枚举落库形态、关系排序、富文本存取、服务端默认值 |
| tests/test_seed.py | 11 | 六空间六业态、25 行设施、12 项编码、幂等、reset、图注一致性 |
| tests/test_richtext.py | 8 | 白名单保留、脚本剥离、事件属性、链接协议、未闭合补齐、超长拒绝 |
| tests/test_api.py | 11 | 健康探针、列表、详情、404、草稿隐藏、契约无价格字段、租户头校验 |
| tests/test_migration.py | 4 | 往返、回退清空、模型与迁移 compare_metadata 漂移比对、PostgreSQL 方言 DDL |

## 复现命令

    python -m pytest -v --junitxml=docs/evidence/junit.xml
    python scripts/check_migration.py
    python scripts/dump_schema.py --dialect sqlite
    python scripts/dump_schema.py --dialect postgres
    python -m alembic upgrade head
    python -m app.seed --reset --print-csv
    python scripts/api_smoke.py
    python scripts/ac_states.py
    python scripts/hygiene_scan.py

    # PostgreSQL 16.16 实跑（先把 TEST_DATABASE_URL 设为 PG16 连接串；迁移脚本用 DATABASE_URL）
    python -m pytest -v -p no:warnings --no-header
    python scripts/pg16_test.py --out docs/evidence/pg16/04-pytest-pg16.log
    python scripts/check_migration.py --dsn-env DATABASE_URL
    python scripts/pg16_verify.py --out docs/evidence/pg16

SQLite 命令的输出保留在 docs/evidence/ 对应旧日志，末尾均有 EXIT=0 行；PG16 命令的输出在 docs/evidence/pg16/（00 到 04），其中 04 由 pg16_test.py 在真实 PG16 上逐条跑出 73 passed in 238.02s（EXIT=0），alembic check 输出 No new upgrade operations detected.。
