"""Add application_projects and Stage B-F project/template/version/cover-letter columns.

Revision ID: 0007_application_projects_and_mcp_full
Revises: 0006_stage8_management_exports
Create Date: 2026-12-13 23:30:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0007_application_projects_and_mcp_full"
down_revision = "0006_stage8_management_exports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "application_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("folder_slug", sa.String(length=120), nullable=False),
        sa.Column("company", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("role_title", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("job_url", sa.String(length=1000), nullable=False, server_default=""),
        sa.Column("job_description", sa.Text(), nullable=False, server_default=""),
        sa.Column("notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("tags", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("folder_slug", name="uq_application_projects_folder_slug"),
    )
    op.create_index(
        "ix_application_projects_folder_slug",
        "application_projects",
        ["folder_slug"],
        unique=True,
    )
    op.create_index(
        "ix_application_projects_status",
        "application_projects",
        ["status"],
    )

    op.add_column("resume_documents", sa.Column("project_id", sa.String(length=36), nullable=True))
    op.create_index("ix_resume_documents_project_id", "resume_documents", ["project_id"])

    op.add_column("cover_letters", sa.Column("project_id", sa.String(length=36), nullable=True))
    op.add_column(
        "cover_letters",
        sa.Column("formatting_json", sa.JSON(), nullable=False, server_default="{}"),
    )
    op.create_index("ix_cover_letters_project_id", "cover_letters", ["project_id"])

    op.add_column("export_history", sa.Column("project_id", sa.String(length=36), nullable=True))
    op.create_index("ix_export_history_project_id", "export_history", ["project_id"])

    op.add_column(
        "resume_versions",
        sa.Column("origin", sa.String(length=32), nullable=False, server_default="api"),
    )

    op.add_column(
        "template_configs",
        sa.Column("base_template_id", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "template_configs",
        sa.Column("name", sa.String(length=160), nullable=True),
    )
    op.add_column(
        "template_configs",
        sa.Column("description", sa.Text(), nullable=True),
    )
    op.add_column(
        "template_configs",
        sa.Column("is_custom", sa.Boolean(), nullable=False, server_default=sa.text("0")),
    )


def downgrade() -> None:
    op.drop_column("template_configs", "is_custom")
    op.drop_column("template_configs", "description")
    op.drop_column("template_configs", "name")
    op.drop_column("template_configs", "base_template_id")

    op.drop_column("resume_versions", "origin")

    op.drop_index("ix_export_history_project_id", table_name="export_history")
    op.drop_column("export_history", "project_id")

    op.drop_index("ix_cover_letters_project_id", table_name="cover_letters")
    op.drop_column("cover_letters", "formatting_json")
    op.drop_column("cover_letters", "project_id")

    op.drop_index("ix_resume_documents_project_id", table_name="resume_documents")
    op.drop_column("resume_documents", "project_id")

    op.drop_index("ix_application_projects_status", table_name="application_projects")
    op.drop_index("ix_application_projects_folder_slug", table_name="application_projects")
    op.drop_table("application_projects")
