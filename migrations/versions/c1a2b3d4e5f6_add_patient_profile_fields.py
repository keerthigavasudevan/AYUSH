"""Add patient profile fields and allow public registration.

Revision ID: c1a2b3d4e5f6
Revises: f050eaecc3fa
Create Date: 2026-12-27 20:30:00.000000

"""
from alembic import op
import sqlalchemy as sa


revision = "c1a2b3d4e5f6"
down_revision = "f050eaecc3fa"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("patients", schema=None) as batch_op:
        batch_op.add_column(sa.Column("gender", sa.String(length=30), nullable=True))
        batch_op.add_column(sa.Column("mobile", sa.String(length=20), nullable=True))
        batch_op.add_column(
            sa.Column("blood_group", sa.String(length=10), nullable=True)
        )
        batch_op.add_column(sa.Column("address", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("existing_conditions", sa.Text(), nullable=True)
        )
        batch_op.add_column(sa.Column("allergies", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("previous_surgeries", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("current_medications", sa.Text(), nullable=True)
        )
        batch_op.add_column(
            sa.Column("emergency_contact_name", sa.String(length=160), nullable=True)
        )
        batch_op.add_column(
            sa.Column("emergency_contact_mobile", sa.String(length=20), nullable=True)
        )
        batch_op.alter_column(
            "created_by",
            existing_type=sa.String(length=36),
            nullable=True,
        )


def downgrade():
    with op.batch_alter_table("patients", schema=None) as batch_op:
        batch_op.drop_column("emergency_contact_mobile")
        batch_op.drop_column("emergency_contact_name")
        batch_op.drop_column("current_medications")
        batch_op.drop_column("previous_surgeries")
        batch_op.drop_column("allergies")
        batch_op.drop_column("existing_conditions")
        batch_op.drop_column("address")
        batch_op.drop_column("blood_group")
        batch_op.drop_column("mobile")
        batch_op.drop_column("gender")
        batch_op.alter_column(
            "created_by",
            existing_type=sa.String(length=36),
            nullable=False,
        )
