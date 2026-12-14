"""Add Career Vault tables for all 11 verified profile sections.

Revision ID: 0002_career_vault
Revises: 0001_initial_schema
Create Date: 2026-12-12 23:00:00.000000
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0002_career_vault"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "career_personal_info",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("first_name", sa.String(length=120), nullable=False),
        sa.Column("last_name", sa.String(length=120), nullable=False),
        sa.Column("professional_title", sa.String(length=180), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("phone", sa.String(length=64), nullable=False),
        sa.Column("street_address", sa.String(length=255), nullable=False),
        sa.Column("postal_code", sa.String(length=32), nullable=False),
        sa.Column("city", sa.String(length=120), nullable=False),
        sa.Column("country", sa.String(length=120), nullable=False),
        sa.Column("date_of_birth", sa.String(length=32), nullable=False),
        sa.Column("nationality", sa.String(length=120), nullable=False),
        sa.Column("linkedin_url", sa.String(length=500), nullable=False),
        sa.Column("github_url", sa.String(length=500), nullable=False),
        sa.Column("portfolio_url", sa.String(length=500), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "career_professional_summary",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("headline", sa.String(length=200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("years_of_experience", sa.Integer(), nullable=True),
        sa.Column("core_strengths", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "career_employments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("employer", sa.String(length=200), nullable=False),
        sa.Column("position", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=180), nullable=False),
        sa.Column("employment_type", sa.String(length=40), nullable=False),
        sa.Column("start_date", sa.String(length=16), nullable=False),
        sa.Column("end_date", sa.String(length=16), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("responsibilities", sa.JSON(), nullable=False),
        sa.Column("achievements", sa.JSON(), nullable=False),
        sa.Column("technologies", sa.JSON(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_employments_display_order", "career_employments", ["display_order"], unique=False)

    op.create_table(
        "career_educations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("institution", sa.String(length=200), nullable=False),
        sa.Column("degree", sa.String(length=160), nullable=False),
        sa.Column("field_of_study", sa.String(length=200), nullable=False),
        sa.Column("start_date", sa.String(length=16), nullable=False),
        sa.Column("end_date", sa.String(length=16), nullable=True),
        sa.Column("is_current", sa.Boolean(), nullable=False),
        sa.Column("grade", sa.String(length=64), nullable=False),
        sa.Column("coursework", sa.JSON(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_educations_display_order", "career_educations", ["display_order"], unique=False)

    op.create_table(
        "career_technical_skills",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("category", sa.String(length=100), nullable=False),
        sa.Column("proficiency", sa.String(length=32), nullable=False),
        sa.Column("years_experience", sa.Float(), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_technical_skills_display_order", "career_technical_skills", ["display_order"], unique=False)

    op.create_table(
        "career_soft_skills",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_soft_skills_display_order", "career_soft_skills", ["display_order"], unique=False)

    op.create_table(
        "career_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("technologies", sa.JSON(), nullable=False),
        sa.Column("role", sa.String(length=160), nullable=False),
        sa.Column("achievements", sa.JSON(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.Column("start_date", sa.String(length=16), nullable=True),
        sa.Column("end_date", sa.String(length=16), nullable=True),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_projects_display_order", "career_projects", ["display_order"], unique=False)

    op.create_table(
        "career_certifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("issuer", sa.String(length=200), nullable=False),
        sa.Column("issue_date", sa.String(length=16), nullable=True),
        sa.Column("expiry_date", sa.String(length=16), nullable=True),
        sa.Column("credential_id", sa.String(length=160), nullable=False),
        sa.Column("credential_url", sa.String(length=500), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_certifications_display_order", "career_certifications", ["display_order"], unique=False)

    op.create_table(
        "career_languages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("language", sa.String(length=100), nullable=False),
        sa.Column("proficiency_level", sa.String(length=40), nullable=False),
        sa.Column("notes", sa.String(length=255), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_languages_display_order", "career_languages", ["display_order"], unique=False)

    op.create_table(
        "career_achievements",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("issuer", sa.String(length=200), nullable=False),
        sa.Column("date", sa.String(length=16), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("display_order", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_career_achievements_display_order", "career_achievements", ["display_order"], unique=False)

    op.create_table(
        "career_additional_info",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("notice_period", sa.String(length=160), nullable=False),
        sa.Column("work_authorization", sa.String(length=200), nullable=False),
        sa.Column("relocation_willingness", sa.String(length=160), nullable=False),
        sa.Column("driving_license", sa.String(length=100), nullable=False),
        sa.Column("volunteering", sa.Text(), nullable=False),
        sa.Column("interests", sa.JSON(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("career_additional_info")
    op.drop_index("ix_career_achievements_display_order", table_name="career_achievements")
    op.drop_table("career_achievements")
    op.drop_index("ix_career_languages_display_order", table_name="career_languages")
    op.drop_table("career_languages")
    op.drop_index("ix_career_certifications_display_order", table_name="career_certifications")
    op.drop_table("career_certifications")
    op.drop_index("ix_career_projects_display_order", table_name="career_projects")
    op.drop_table("career_projects")
    op.drop_index("ix_career_soft_skills_display_order", table_name="career_soft_skills")
    op.drop_table("career_soft_skills")
    op.drop_index("ix_career_technical_skills_display_order", table_name="career_technical_skills")
    op.drop_table("career_technical_skills")
    op.drop_index("ix_career_educations_display_order", table_name="career_educations")
    op.drop_table("career_educations")
    op.drop_index("ix_career_employments_display_order", table_name="career_employments")
    op.drop_table("career_employments")
    op.drop_table("career_professional_summary")
    op.drop_table("career_personal_info")
