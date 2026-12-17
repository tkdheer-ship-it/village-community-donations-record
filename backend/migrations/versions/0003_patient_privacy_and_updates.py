"""Add patient publication consent, internal notes, and update tracking."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_patient_privacy"
down_revision: Union[str, None] = "0002_user_role"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("patients") as batch_op:
        batch_op.add_column(sa.Column("internal_notes", sa.Text(), nullable=True))
        batch_op.add_column(
            sa.Column("publication_consent", sa.Boolean(), nullable=False, server_default=sa.false())
        )
        batch_op.add_column(
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now())
        )
        batch_op.add_column(
            sa.Column(
                "updated_by",
                sa.Integer(),
                sa.ForeignKey(
                    "committee_users.id",
                    name="fk_patients_updated_by_committee_users",
                    ondelete="RESTRICT",
                ),
                nullable=True,
            )
        )
    op.create_index(
        "ix_patients_public_visibility", "patients", ["is_active", "publication_consent", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_patients_public_visibility", table_name="patients")
    with op.batch_alter_table("patients") as batch_op:
        batch_op.drop_column("updated_by")
        batch_op.drop_column("updated_at")
        batch_op.drop_column("publication_consent")
        batch_op.drop_column("internal_notes")
