"""Add purposes to team and created_by to team and team_member.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("team", sa.Column("purposes", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("team", sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True))
    op.add_column("team_member", sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True))


def downgrade() -> None:
    op.drop_column("team_member", "created_by")
    op.drop_column("team", "created_by")
    op.drop_column("team", "purposes")
