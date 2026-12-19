# 字段字典 · 空间与设施数据层（工单 3041）

版本对应迁移 2b7f1c9d4e03。三张表都带同一套业务字段，下文在「统一业务字段」一节集中说明，各表只列本表专有列。枚举列在 PostgreSQL 与 SQLite 上都落为 VARCHAR(32) 加 CHECK 约束，取值集合与 app/enums.py 一一对应。

## 一、统一业务字段（三表共有）

| 列名 | 类型 | 可空 | 默认 | 说明 |
| --- | --- | --- | --- | --- |
| id | UUID | 否 | 应用生成 uuid4 | 主键，约束名 pk_表名 |
| org_id | UUID | 否 | 无 | 会员企业标识，租户隔离第一维 |
| site_id | UUID | 否 | 无 | 场地标识，同一企业可有多个场地 |
| created_at | TIMESTAMP WITH TIME ZONE | 否 | 数据库当前时间 | 创建时间，由数据库默认值写入 |
| created_by | UUID | 否 | 无 | 创建人账号标识，平台账号体系提供 |
| updated_at | TIMESTAMP WITH TIME ZONE | 否 | 数据库当前时间，更新时自动刷新 | 最后更新时间 |
| deleted_at | TIMESTAMP WITH TIME ZONE | 是 | 无 | 软删除时间；为空表示有效，非空表示已删除 |

软删除约定：删除只写 deleted_at，不删行；官网查询一律附加 deleted_at IS NULL 条件。审计与追责由平台审计日志承担，本单字段集不含删除人列。

## 二、site_space（空间主表）

| 列名 | 类型 | 可空 | 默认 | 约束与取值 | 说明 |
| --- | --- | --- | --- | --- | --- |
| slug | VARCHAR(64) | 否 | 无 | 与 org_id、site_id 组成唯一键 uq_site_space_org_site_slug | 官网地址片段，小写字母与连字符 |
| name | VARCHAR(120) | 否 | 无 | 无 | 空间名称，展示在卡片与详情标题 |
| floor_label | VARCHAR(32) | 否 | 无 | 无 | 楼层文字，如 3F 东区、5F-02，不做结构化拆分 |
| area_sqm | INTEGER | 否 | 无 | ck_site_space_area_sqm_non_negative | 面积，平方米整数 |
| capacity_min | INTEGER | 否 | 1 | ck_site_space_capacity_min_non_negative | 建议人数下限 |
| capacity_max | INTEGER | 否 | 无 | ck_site_space_capacity_range 要求不小于 capacity_min | 容纳人数上限 |
| space_type | VARCHAR(32) | 否 | 无 | ck_site_space_space_type_enum 限定六值 | 业态，取值见第三节 |
| summary | VARCHAR(80) | 否 | 无 | ck_site_space_summary_length 要求 length 不超过 80 | 卡片摘要，按字符计数 |
| description | TEXT | 否 | 无 | 应用层白名单清洗后写入 | 详情富文本，允许的标签见 README 对接点 |
| cover_media_id | UUID | 是 | 无 | 无外键，指向媒体中心条目 | 封面媒体，可空；为空时前端显示默认图 |
| sort_order | INTEGER | 否 | 0 | ck_site_space_sort_order_non_negative | 展示排序，数值小在前 |
| status | VARCHAR(32) | 否 | draft | ck_site_space_space_status_enum 限定三值 | 发布状态，官网只展示 published |

索引：ix_site_space_listing 覆盖 org_id、site_id、status、sort_order 四列，对应官网列表的过滤与排序条件。

容量与摘要的校验分三层：模型校验器在赋值时给出可读报错；检查约束在数据库层兜底，防止绕过 ORM 的写入；Pydantic 响应模型再用 max_length 守住对外契约。

## 三、枚举取值

space_type 六值（对应空间六种形态）：

| 取值 | 中文含义 |
| --- | --- |
| open_desk | 共享工位区 |
| private_office | 独立办公室 |
| meeting_room | 洽谈室 / 会议室 |
| event_hall | 路演厅 / 活动厅 |
| lounge | 会客廊 / 休息区 |
| podcast_studio | 播客间 / 录音间 |

status 三值：draft（草稿，官网不可见）、published（已发布）、archived（已下架，保留数据）。

facility_code 十二值：

| 取值 | 中文含义 | 取值 | 中文含义 |
| --- | --- | --- | --- |
| projector | 投影仪 | whiteboard | 白板 |
| video_conf | 视频会议设备 | phone_booth | 单人电话亭 |
| coffee | 咖啡机 | locker | 储物柜 |
| shower | 淋浴间 | accessible_toilet | 无障碍卫生间 |
| printer | 打印机 | wifi | 无线网络 |
| parking | 停车位 | mother_room | 母婴室 |

## 四、site_space_facility（空间设施）

| 列名 | 类型 | 可空 | 默认 | 约束与取值 | 说明 |
| --- | --- | --- | --- | --- | --- |
| space_id | UUID | 否 | 无 | 外键指向 site_space.id，ondelete CASCADE | 所属空间，随主表级联删除 |
| facility_code | VARCHAR(32) | 否 | 无 | ck_site_space_facility_facility_code_enum 限定十二值；与 space_id 组成唯一键 uq_site_space_facility_space_code | 设施编码 |
| note | VARCHAR(200) | 是 | 无 | 无 | 现场说明，如「每工位一个，需押金卡」 |

同一空间同一设施只允许一行，避免详情页出现重复条目。

## 五、site_space_gallery（空间图集）

| 列名 | 类型 | 可空 | 默认 | 约束与取值 | 说明 |
| --- | --- | --- | --- | --- | --- |
| space_id | UUID | 否 | 无 | 外键指向 site_space.id，ondelete CASCADE | 所属空间 |
| media_id | UUID | 否 | 无 | 与 space_id 组成唯一键 uq_site_space_gallery_space_media | 媒体中心条目标识 |
| sort_order | INTEGER | 否 | 0 | ck_site_space_gallery_sort_order_non_negative | 展示顺序 |
| caption | VARCHAR(200) | 是 | 无 | 无 | 图注文案，来自媒体中心标题或运营填写 |

索引：ix_site_space_gallery_space_sort 覆盖 space_id 与 sort_order，详情页按空间取图集时直接命中。

## 六、与报价的关系

本单不设任何金额列，空间表、设施表、图集表都不出现价格字段。原因：官网空间介绍不展示价格，报价由独立工单承接，未来若需要按空间计价，应另建报价表并以 space_id 关联，不在此处扩展。

## 七、迁移与回退

upgrade 依次建 site_space、site_space_facility、site_space_gallery 与两个索引；downgrade 先删索引再按 gallery、facility、space 的逆序删表，不残留对象。SQLite 上通过 batch 模式完成，PostgreSQL 上直接执行原生语句。PostgreSQL 16.16 真库的 upgrade → downgrade base → upgrade → alembic check 实测记录见 docs/evidence/pg16/01-alembic-roundtrip.log，实库列、约束与索引目录见 docs/evidence/pg16/02-schema-catalog.log；docs/evidence/01-migration-roundtrip.log 与 docs/evidence/04-schema-postgres.sql 是上一版 SQLite 实跑 / 离线方言编译的历史对照。