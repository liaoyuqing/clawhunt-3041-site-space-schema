"""create site space tables

新建官网「空间介绍」三张表：site_space、site_space_facility、site_space_gallery。

设计要点（逐条对应工单 3041 的「本单范围」，字段释义见 docs/field-dictionary.md）：

1. 三表统一业务字段：id(UUID)、org_id、site_id、created_at、created_by、updated_at、
   deleted_at；业务删除走 deleted_at 软删除，物理删除只用于级联清理。
2. space_type、facility_code、status 三个受控取值用 VARCHAR(32) + CHECK 落地
   （模型侧声明为 sa.Enum(native_enum=False, create_constraint=True)）。这样 PostgreSQL
   与 SQLite 行为一致，且 downgrade 只需删表，不必额外 DROP TYPE，迁移完全可逆。
3. capacity_min <= capacity_max 由 CHECK 约束 ck_site_space_capacity_range 保证，
   容量下限同时要求非负。
4. summary 上限 80 字：VARCHAR(80) 在 PostgreSQL 按字符计长，另加
   CHECK (length(summary) <= 80)，使 SQLite 下的行为与 PostgreSQL 对齐。
5. 不设价格字段：官网不展示价格，定价由订单与合同域承担，本库不落价格。
6. 两张子表以 ON DELETE CASCADE 指向 site_space.id；同一空间同一设施、同一媒体各只允许一行。

本文件由 alembic revision --autogenerate 生成后做了三处人工整理：把业务字段排到列首、
把 batch 模式下的索引创建换成通用 op.create_index、把 server_default 的方言写法统一为
CURRENT_TIMESTAMP（PostgreSQL 与 SQLite 均支持）。表结构与 app/models 保持一一对应。

Revision ID: 2b7f1c9d4e03
Revises:
Create Date: 2026-12-13 10:02:42.611127
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = '2b7f1c9d4e03'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

SPACE_TYPE_ENUM = sa.Enum(
    'open_desk',
    'private_office',
    'meeting_room',
    'event_hall',
    'lounge',
    'podcast_studio',
    name='space_type_enum',
    native_enum=False,
    create_constraint=True,
    length=32,
)

FACILITY_CODE_ENUM = sa.Enum(
    'projector',
    'whiteboard',
    'video_conf',
    'phone_booth',
    'coffee',
    'locker',
    'shower',
    'accessible_toilet',
    'printer',
    'wifi',
    'parking',
    'mother_room',
    name='facility_code_enum',
    native_enum=False,
    create_constraint=True,
    length=32,
)

SPACE_STATUS_ENUM = sa.Enum(
    'draft',
    'published',
    'archived',
    name='space_status_enum',
    native_enum=False,
    create_constraint=True,
    length=32,
)


def upgrade() -> None:
    op.create_table(
        'site_space',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('site_id', sa.Uuid(), nullable=False),
        sa.Column('slug', sa.String(length=64), nullable=False),
        sa.Column('name', sa.String(length=120), nullable=False),
        sa.Column('floor_label', sa.String(length=32), nullable=False),
        sa.Column('area_sqm', sa.Integer(), nullable=False),
        sa.Column('capacity_min', sa.Integer(), server_default=sa.text('1'), nullable=False),
        sa.Column('capacity_max', sa.Integer(), nullable=False),
        sa.Column('space_type', SPACE_TYPE_ENUM, nullable=False),
        sa.Column('summary', sa.String(length=80), nullable=False),
        sa.Column('description', sa.Text(), nullable=False),
        sa.Column('cover_media_id', sa.Uuid(), nullable=True),
        sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column(
            'status',
            SPACE_STATUS_ENUM,
            server_default=sa.text("'draft'"),
            nullable=False,
        ),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            'area_sqm >= 0', name=op.f('ck_site_space_area_sqm_non_negative')
        ),
        sa.CheckConstraint(
            'capacity_min <= capacity_max', name=op.f('ck_site_space_capacity_range')
        ),
        sa.CheckConstraint(
            'capacity_min >= 0', name=op.f('ck_site_space_capacity_min_non_negative')
        ),
        sa.CheckConstraint(
            'length(summary) <= 80', name=op.f('ck_site_space_summary_length')
        ),
        sa.CheckConstraint(
            'sort_order >= 0', name=op.f('ck_site_space_sort_order_non_negative')
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_site_space')),
        sa.UniqueConstraint(
            'org_id', 'site_id', 'slug', name='uq_site_space_org_site_slug'
        ),
    )
    op.create_index(
        'ix_site_space_listing',
        'site_space',
        ['org_id', 'site_id', 'status', 'sort_order'],
        unique=False,
    )

    op.create_table(
        'site_space_facility',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('site_id', sa.Uuid(), nullable=False),
        sa.Column('space_id', sa.Uuid(), nullable=False),
        sa.Column('facility_code', FACILITY_CODE_ENUM, nullable=False),
        sa.Column('note', sa.String(length=200), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ['space_id'],
            ['site_space.id'],
            name=op.f('fk_site_space_facility_space_id_site_space'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_site_space_facility')),
        sa.UniqueConstraint(
            'space_id', 'facility_code', name='uq_site_space_facility_space_code'
        ),
    )

    op.create_table(
        'site_space_gallery',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('org_id', sa.Uuid(), nullable=False),
        sa.Column('site_id', sa.Uuid(), nullable=False),
        sa.Column('space_id', sa.Uuid(), nullable=False),
        sa.Column('media_id', sa.Uuid(), nullable=False),
        sa.Column('sort_order', sa.Integer(), server_default=sa.text('0'), nullable=False),
        sa.Column('caption', sa.String(length=200), nullable=True),
        sa.Column(
            'created_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('created_by', sa.Uuid(), nullable=False),
        sa.Column(
            'updated_at',
            sa.DateTime(timezone=True),
            server_default=sa.text('CURRENT_TIMESTAMP'),
            nullable=False,
        ),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            'sort_order >= 0', name=op.f('ck_site_space_gallery_sort_order_non_negative')
        ),
        sa.ForeignKeyConstraint(
            ['space_id'],
            ['site_space.id'],
            name=op.f('fk_site_space_gallery_space_id_site_space'),
            ondelete='CASCADE',
        ),
        sa.PrimaryKeyConstraint('id', name=op.f('pk_site_space_gallery')),
        sa.UniqueConstraint(
            'space_id', 'media_id', name='uq_site_space_gallery_space_media'
        ),
    )
    op.create_index(
        'ix_site_space_gallery_space_sort',
        'site_space_gallery',
        ['space_id', 'sort_order'],
        unique=False,
    )


def downgrade() -> None:
    """按外键依赖逆序回退：先索引、再子表、最后主表，可反复执行。"""
    op.drop_index('ix_site_space_gallery_space_sort', table_name='site_space_gallery')
    op.drop_table('site_space_gallery')
    op.drop_table('site_space_facility')
    op.drop_index('ix_site_space_listing', table_name='site_space')
    op.drop_table('site_space')
