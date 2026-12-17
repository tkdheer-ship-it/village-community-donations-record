"""Add nullable per-committee donation idempotency keys."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0005_donation_idempotency"
down_revision: Union[str, None] = "0004_donation_demo"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("donations") as batch_op:
        batch_op.add_column(sa.Column("idempotency_key", sa.String(length=128), nullable=True))
        batch_op.create_unique_constraint(
            "uq_donations_creator_idempotency_key", ["created_by", "idempotency_key"]
        )


def downgrade() -> None:
    with op.batch_alter_table("donations") as batch_op:
        batch_op.drop_constraint("uq_donations_creator_idempotency_key", type_="unique")
        batch_op.drop_column("idempotency_key")
