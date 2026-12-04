"""Add purposes to team and created_by to team and team_member.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
"""

import json

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b8c9d0e1f2a3"
down_revision = "a7b8c9d0e1f2"
branch_labels = None
depends_on = None


def _parse_purposes(description: str | None) -> list[str]:
    if not description:
        return []
    seen: dict[str, None] = {}
    for part in description.split(","):
        cleaned = part.strip()
        if cleaned and cleaned not in seen:
            seen[cleaned] = None
    return list(seen.keys())


def backfill_team_purposes(conn) -> None:
    rows = conn.execute(
        sa.text("SELECT id, description FROM team WHERE description IS NOT NULL AND purposes IS NULL")
    ).fetchall()
    for team_id, description in rows:
        purposes = _parse_purposes(description)
        if purposes:
            conn.execute(
                sa.text("UPDATE team SET purposes = CAST(:purposes AS jsonb) WHERE id = :id"),
                {"id": team_id, "purposes": json.dumps(purposes)},
            )


def upgrade() -> None:
    op.add_column("team", sa.Column("purposes", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("team", sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True))
    op.add_column("team_member", sa.Column("created_by", sa.Integer(), sa.ForeignKey("user.id", ondelete="SET NULL"), nullable=True))
    backfill_team_purposes(op.get_bind())


def downgrade() -> None:
    op.drop_column("team_member", "created_by")
    op.drop_column("team", "created_by")
    op.drop_column("team", "purposes")
