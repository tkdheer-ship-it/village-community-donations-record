"""Add committee authorization roles."""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_user_role"
down_revision: Union[str, None] = "0001_initial"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "committee_users",
        sa.Column("role", sa.String(length=20), nullable=False, server_default="committee"),
    )


def downgrade() -> None:
    op.drop_column("committee_users", "role")
