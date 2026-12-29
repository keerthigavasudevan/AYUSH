"""Add patient profile fields and allow public registration.

Revision ID: c1a2b3d4e5f6
Revises: f050eaecc3fa
Create Date: 2026-12-29

"""
from alembic import op
import sqlalchemy as sa


revision = "c1a2b3d4e5f6"
down_revision = "f050eaecc3fa"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_columns = {
        column["name"] for column in inspector.get_columns("patients")
    }
    columns = {
        "gender": sa.Column("gender", sa.String(length=30), nullable=True),
        "mobile": sa.Column("mobile", sa.String(length=20), nullable=True),
        "blood_group": sa.Column("blood_group", sa.String(length=10), nullable=True),
        "address": sa.Column("address", sa.Text(), nullable=True),
        "existing_conditions": sa.Column(
            "existing_conditions", sa.Text(), nullable=True
        ),
        "allergies": sa.Column("allergies", sa.Text(), nullable=True),
        "previous_surgeries": sa.Column(
            "previous_surgeries", sa.Text(), nullable=True
        ),
        "current_medications": sa.Column(
            "current_medications", sa.Text(), nullable=True
        ),
        "emergency_contact_name": sa.Column(
            "emergency_contact_name", sa.String(length=160), nullable=True
        ),
        "emergency_contact_mobile": sa.Column(
            "emergency_contact_mobile", sa.String(length=20), nullable=True
        ),
    }

    with op.batch_alter_table("patients", schema=None) as batch_op:
        for name, column in columns.items():
            if name not in existing_columns:
                batch_op.add_column(column)
        batch_op.alter_column(
            "created_by",
            existing_type=sa.String(length=36),
            nullable=True,
        )

    unique_constraints = {
        constraint["name"]
        for constraint in inspector.get_unique_constraints("patients")
    }
    if "uq_patients_mobile" not in unique_constraints:
        with op.batch_alter_table("patients", schema=None) as batch_op:
            batch_op.create_unique_constraint(
                "uq_patients_mobile", ["mobile"]
            )


def downgrade():
    with op.batch_alter_table("patients", schema=None) as batch_op:
        batch_op.drop_constraint("uq_patients_mobile", type_="unique")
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
