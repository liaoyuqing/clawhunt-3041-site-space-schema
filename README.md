# 会员空间官网 · 空间与设施数据层（工单 3041）

本仓库交付商务会员空间平台官网「空间展示」模块的数据层：三张业务表、一次可逆的 Alembic 迁移、一份可重复执行的虚构种子数据，以及覆盖字段、约束、迁移与只读接口的自动化测试。仓库内全部数据为虚构内容，不含任何真实企业名称或个人信息。

## 一、交付范围

| 交付物 | 位置 | 说明 |
| --- | --- | --- |
| SQLAlchemy 模型 | app/models/ | site_space、site_space_facility、site_space_gallery 三表，统一业务字段 |
| Alembic 迁移 | migrations/versions/2b7f1c9d4e03_create_site_space_tables.py | upgrade 建三表两索引，downgrade 逆序删净 |
| 种子脚本 | app/seed.py | 6 个虚构空间覆盖 6 种业态，25 行设施覆盖 12 项编码，19 行图集 |
| 自动化测试 | tests/ | 73 条用例，SQLite 与 PostgreSQL 16 各实跑一遍，全部通过 |
| 字段字典 | docs/field-dictionary.md | 逐字段类型、约束、取值与官网展示关系 |
| 取证脚本 | scripts/ | 迁移往返、PG16 专 Schema 实测、PG16 全量 pytest 留痕、建表语句导出、接口冒烟、卫生扫描、状态矩阵 |
| 运行证据 | docs/evidence/ 与 docs/checks/ | PostgreSQL 16.16 实跑日志在 docs/evidence/pg16/；其余 SQLite 日志作为回归基线保留 |

## 二、运行环境

- Python 3.11 及以上（本次实测 3.11.9）
- 生产数据库 PostgreSQL 16（含 pgvector 扩展；本单不建向量列，扩展由平台镜像提供）
- 默认复跑使用 SQLite（Python 内置驱动），不需要外部服务；PostgreSQL 16 是订单约定的数据库，本次返修已用真实 PostgreSQL 16.16 实例复跑迁移、漂移比对与全部 73 条用例，连接串只从环境变量读取
- 依赖版本见 requirements.txt：SQLAlchemy 2.0.36、Alembic 1.14.0、Pydantic 2.10.4、FastAPI 0.115.6、psycopg 3.2.3、pytest 8.3.4

安装与验证（默认 SQLite 回退，不需要外部服务）：

    pip install -r requirements.txt
    python -m pytest -q
    python scripts/check_migration.py

PostgreSQL 16 实跑（先安装 requirements.txt，把环境变量 DATABASE_URL 设为 postgresql+psycopg:// 开头的 PG16 连接串；pytest 也读取 TEST_DATABASE_URL 且优先，只设 DATABASE_URL 时回退使用它）：

    python -m pytest -v -p no:warnings --no-header
    python scripts/pg16_test.py --out docs/evidence/pg16/04-pytest-pg16.log
    python scripts/check_migration.py --dsn-env DATABASE_URL
    python scripts/pg16_verify.py --out docs/evidence/pg16

pytest 在 PG 模式下为每条用例建立独立的 r3041_t_<hex10> schema 并在结束时 DROP CASCADE，不碰 public 与数据库级对象；pg16_verify.py 自建 r3041_verify_<hex8> schema，跑完后同样清理。两者都要求连接角色能在目标库创建、删除 schema。

## 三、迁移

连接串只从环境变量读取，代码中不写死地址与口令：

- DATABASE_URL：缺省为 sqlite+pysqlite:///./var/site_space.db（相对仓库根，首次运行自动建目录）
- SITE_SPACE_SQL_ECHO：设为 1 时打印 SQL，便于排查
- TEST_DATABASE_URL：设置后优先供 tests/conftest.py 使用；必须是 PostgreSQL 后端才启用 PG 分支，否则回退 SQLite
 - SITE_SPACE_PG_SCHEMA：可选，PostgreSQL 上限定迁移与查询使用的 schema（只接受字母、数字、下划线，长度 1 到 63）；测试与取证脚本会自动创建专用 schema 并临时设置它

常用命令：

    python -m alembic upgrade head
    python -m alembic downgrade base
    python -m alembic current
    python -m alembic upgrade head --sql

本地 SQLite 迁移在 env.py 里启用 batch 模式（render_as_batch），PostgreSQL 上直接执行原生 ALTER，不需要额外参数。最后一条命令是离线模式，只用于在没有数据库的情况下导出 PostgreSQL 方言的建表语句；真实 PG16 执行时用前三条加 `python -m alembic check`。

PG16 实跑时，迁移的 created_at/updated_at 服务端默认值在数据库目录里是 now()（SQLite 仍编译为 CURRENT_TIMESTAMP）；主键与外键落为 uuid，时间列落为 timestamp with time zone。

迁移可逆性由 scripts/check_migration.py 与 scripts/pg16_verify.py 实测。SQLite 历史基线见 docs/evidence/01-migration-roundtrip.log（SQLiteImpl）；PostgreSQL 16.16 真库依次 alembic upgrade head、downgrade base、upgrade head、check 的原始输出见 docs/evidence/pg16/01-alembic-roundtrip.log，末行 ROUNDTRIP_AND_CHECK=PASS。服务端 select version() 原始输出见 docs/evidence/pg16/00-server-version.log；实库列、约束、索引目录见 02-schema-catalog.log；默认值与约束行为探针见 03-constraint-behavior.log；全部 73 条用例在 PG16 上逐条通过见 04-pytest-pg16.log。

## 四、种子数据

    python -m app.seed --reset --print-csv

输出 6 行空间 CSV、汇总行与 SEED EXIT=0；--reset 会先清空该租户与场地范围内的行，主键由 slug 派生，重建后 id 不变。CSV 结果见 docs/evidence/05-seed.csv。

种子内容（全部虚构）：

| slug | 名称 | 业态 | 楼层 | 面积 | 容量 | 设施数 | 图集数 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| qingyu-open-desk | 青隅共享工位区 | open_desk | 3F 东区 | 420 | 1-24 | 5 | 3 |
| lantan-private-office | 澜台独立办公室 | private_office | 5F-02 | 96 | 2-8 | 4 | 3 |
| muxi-meeting-room | 木樨洽谈室 | meeting_room | 4F-11 | 48 | 4-12 | 4 | 3 |
| shiguang-event-hall | 拾光路演厅 | event_hall | 2F-01 | 320 | 30-120 | 5 | 4 |
| yunqi-lounge | 云栖会客廊 | lounge | 6F-03 | 150 | 6-30 | 4 | 3 |
| huisheng-podcast-studio | 回声播客间 | podcast_studio | 7F-08 | 36 | 1-6 | 3 | 3 |

## 五、只读接口

    python -m uvicorn app.api:create_app --factory

- GET /healthz：存活探针
- GET /api/v1/site-spaces：列表，按 sort_order 升序，只返回已发布且未软删除的空间
- GET /api/v1/site-spaces/{slug}：详情，附设施清单、图集与媒体元数据

租户由网关注入的请求头传递：X-Org-Id 与 X-Site-Id。缺少请求头返回 422，格式不是 UUID 返回 400，其他租户查询返回空列表。响应体与 OpenAPI 契约内都不存在价格类字段（tests/test_api.py 有用例守住）。

## 六、对外对接点（桩与后续工单）

1. 媒体中心：cover_media_id 与 site_space_gallery.media_id 指向媒体中心条目。当前 app/media_stub.py 以 uuid5 生成稳定 id，解析结果只有 kind、caption、width、height，不含访问地址。媒体中心工单提供真实解析接口后，替换 resolve() 实现即可，数据库字段与响应结构不变。
2. 租户与权限：本仓库不实现登录与鉴权，只消费网关写入的 X-Org-Id、X-Site-Id。会员身份与角色由账号工单负责。
3. 富文本编辑器：description 落库前经 app/richtext.py 白名单清洗，与编辑器工单约定同一份标签与链接白名单（p、br、strong、em、u、s、ul、ol、li、h3、h4、blockquote、a；链接只放行 http、https、mailto）。
4. 报价与订单：本单不设价格字段，官网不展示价格；价格相关数据由后续报价工单另建表，不并入空间表。

## 七、数据约定

- 主键为 UUID；三张业务表都带 org_id、site_id、created_at、created_by、updated_at、deleted_at
- 删除采用软删除：只写 deleted_at，官网查询一律过滤软删除行；子表随主表由外键级联清理
- 枚举列以 VARCHAR(32) 加 CHECK 约束落地（native_enum=False），PostgreSQL 与 SQLite 行为一致，回退时只需删表，不必处理独立类型
- capacity_min 不得大于 capacity_max，由命名检查约束 ck_site_space_capacity_range 保证
- summary 上限 80 字：模型层长度、检查约束与 Pydantic 校验三处同口径
- 金额以分存整数：本单没有金额字段，因此不出现该列
- 配置与密钥只读环境变量，仓库内不含凭据

## 八、证据索引

主证据为本次返修在真实 PostgreSQL 16.16 上产出的 docs/evidence/pg16/；除 07-hygiene.log 为返修定稿的当前扫描外，下列旧日志是在 SQLite 上跑出的历史基线，保留作回归对照，不再作为 PG 结论的依据。

| 文件 | 内容 |
| --- | --- |
| docs/evidence/pg16/00-server-version.log | select version() 原始输出：PostgreSQL 16.16，server_version_num=160016，以及当前专用 schema 与 search_path |
| docs/evidence/pg16/01-alembic-roundtrip.log | PG16 上 upgrade、downgrade、再 upgrade、alembic check 的实际输出与 EXIT=0 |
| docs/evidence/pg16/02-schema-catalog.log | PG16 实库三表信息：uuid、timestamptz、默认 now()、九条 CHECK 定义（site_space 七条）、主键/唯一/外键/索引 |
| docs/evidence/pg16/03-constraint-behavior.log | PG16 原始 SQL 探针：默认值 now() 与各类越界拒绝；8 条 CHECK 以 SQLSTATE 23514 并按约束名拦截，81 字摘要由 VARCHAR(80) 先以 SQLSTATE 22001 拦截 |
| docs/evidence/pg16/04-pytest-pg16.log | scripts/pg16_test.py 生成的 PG16 全量 pytest 证据：服务端版本、73 条用例逐条结果、73 passed in 238.02s、EXIT=0 |
| docs/evidence/00-environment.log | 历史基线：Python、SQLAlchemy、Alembic 版本 |
| docs/evidence/00-alembic-upgrade.log | 历史基线：缺省 SQLite 库建表过程 |
| docs/evidence/01-migration-roundtrip.log | 历史基线：SQLite upgrade、downgrade、再 upgrade（SQLiteImpl） |
| docs/evidence/02-pytest.log | 历史基线：SQLite 上 73 条用例汇总 |
| docs/evidence/junit.xml | 历史基线：SQLite 同一次运行的机器可读结果 |
| docs/evidence/03-schema-sqlite.sql | 历史基线：SQLite 实库三表建表语句 |
| docs/evidence/04-schema-postgres.sql | 历史基线：PostgreSQL 方言离线编译的建表语句，非实库执行 |
| docs/evidence/05-seed.csv | 种子空间一览 |
| docs/evidence/06-api-smoke.log | 历史基线：SQLite 上接口冒烟 13 项断言 |
| docs/evidence/07-hygiene.log | 返修定稿扫描（本次更新）：54 个文本文件，十二类计数全为 0，HYGIENE EXIT=0 hits=0 |
| docs/checks/ac-states.log | 历史基线：SQLite 上 14 项状态矩阵，固定字段可机读 |

## 九、已知边界

- PostgreSQL 实跑使用平台提供的 16.16 实例中的独立临时 schema，未改服务器配置、未建库，也未验证 pgvector（本单无向量列）；迁移与测试只依赖角色可创建和删除 schema 的权限。
- summary 为 VARCHAR(80) 且另带命名 CHECK ck_site_space_summary_length。PG16 实跑中，81 字直插由列类型宽度先拦截并报 SQLSTATE 22001（psycopg StringDataRightTruncation，SQLAlchemy DataError），CHECK 已在目录中但不会被执行；其余八条 CHECK 越界均由 PG 以 SQLSTATE 23514 且约束名精确匹配拒绝。SQLite 不强制 VARCHAR 长度，81 字由该 CHECK 以 IntegrityError 拒绝。两种方言均保证 80 字通过、81 字不落库，tests/test_constraints.py 按方言断言实际拦截机制。
- 默认零依赖回退仍是 SQLite；PG 模式下测试连接较慢，73 条用例需数分钟。SQLite 与 PG 的 UUID 存储形态、时间列类型不同，以 PG16 实库目录为订单约定数据库的证据。
- SQLite 连接建立时执行 PRAGMA foreign_keys=ON，使外键级联与唯一约束与 PG 行为一致。
- 单个空间的设施条数与图集条数由运营约定，数据库只保证同空间同设施、同空间同媒体不重复。
