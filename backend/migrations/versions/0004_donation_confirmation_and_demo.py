"""Track cash confirmation and simulated online payment completion."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_donation_demo"
down_revision: Union[str, None] = "0003_patient_privacy"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("donations") as batch_op:
        batch_op.add_column(sa.Column("transaction_ref", sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column(
                "confirmed_by",
                sa.Integer(),
                sa.ForeignKey(
                    "committee_users.id", name="fk_donations_confirmed_by_committee_users", ondelete="RESTRICT"
                ),
                nullable=True,
            )
        )
        batch_op.add_column(sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(
            sa.Column(
                "completed_by",
                sa.Integer(),
                sa.ForeignKey(
                    "committee_users.id", name="fk_donations_completed_by_committee_users", ondelete="RESTRICT"
                ),
                nullable=True,
            )
        )
        batch_op.create_unique_constraint("uq_donations_transaction_ref", ["transaction_ref"])


def downgrade() -> None:
    with op.batch_alter_table("donations") as batch_op:
        batch_op.drop_constraint("uq_donations_transaction_ref", type_="unique")
        batch_op.drop_column("completed_by")
        batch_op.drop_column("completed_at")
        batch_op.drop_column("confirmed_by")
        batch_op.drop_column("confirmed_at")
        batch_op.drop_column("transaction_ref")
