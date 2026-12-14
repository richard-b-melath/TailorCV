"""Add template_configs table for saved template customizations.

Revision ID: 0004_template_configs
Revises: 0003_resume_documents
Create Date: 2026-12-13 00:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0004_template_configs"
down_revision = "0003_resume_documents"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "template_configs",
        sa.Column("template_id", sa.String(length=64), nullable=False),
        sa.Column("config_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("template_id"),
    )


def downgrade() -> None:
    op.drop_table("template_configs")
