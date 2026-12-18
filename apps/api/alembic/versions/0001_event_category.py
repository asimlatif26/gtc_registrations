"""event and category, plus reference rows (FP/ST categories, GTC27 event)

Revision ID: 0001
Revises:
Create Date: 2026-12-18 14:31:09.029143
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # citext is needed for case-insensitive emails (person.email, staff_user.email) in later revisions.
    op.execute("CREATE EXTENSION IF NOT EXISTS citext")
    op.create_table(
        "category",
        sa.Column("code", sa.String(length=4), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("uses_seat", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("requires_student_card", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("default_days", sa.SmallInteger(), server_default="7", nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_category")),
        sa.UniqueConstraint("code", name=op.f("uq_category_code")),
    )
    op.create_table(
        "event",
        sa.Column("code", sa.String(length=12), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("venue", sa.Text(), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=False),
        sa.Column("ends_on", sa.Date(), nullable=False),
        sa.Column("institute_applications_open_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registration_opens_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("registration_closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("focal_approval_closes_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("onsite_registration", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("signing_kid", sa.String(length=16), nullable=False),
        sa.Column("handover_gate_check", sa.String(length=8), server_default="note", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("id", sa.UUID(), server_default=sa.text("gen_random_uuid()"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint("handover_gate_check in ('note', 'amber')", name=op.f("ck_event_handover_gate_check")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_event")),
        sa.UniqueConstraint("code", name=op.f("uq_event_code")),
    )
    op.execute(
        """
        INSERT INTO category (code, name, uses_seat, requires_student_card, default_days) VALUES
          ('FP', 'Focal Person', false, false, 7),
          ('ST', 'Student', true, true, 7)
        """
    )
    # Times in UTC; PKT = UTC+5. Registration and focal approvals close 10 Jan 23:59 PKT (DECISIONS S3).
    op.execute(
        """
        INSERT INTO event (code, name, venue, starts_on, ends_on, institute_applications_open_at,
                           registration_opens_at, registration_closes_at, focal_approval_closes_at,
                           onsite_registration, signing_kid, handover_gate_check, is_active)
        VALUES ('GTC27', 'Greening the Capital Conference: Botanical Sciences and Allied Disciplines',
                'Gandhara Citizen Club, F-9 Park, Islamabad', '2027-01-19', '2027-01-21',
                '2026-12-23 19:00+00', '2026-12-26 19:00+00', '2027-01-10 18:59+00', '2027-01-10 18:59+00',
                true, 'gtc27a', 'note', true)
        """
    )


def downgrade() -> None:
    op.drop_table("event")
    op.drop_table("category")
