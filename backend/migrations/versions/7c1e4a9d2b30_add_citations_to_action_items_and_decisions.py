"""add citations to action items and decisions

Revision ID: 7c1e4a9d2b30
Revises: 380a2c5a02f6
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "7c1e4a9d2b30"
down_revision: Union[str, Sequence[str], None] = "380a2c5a02f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("action_items", sa.Column("citations", sa.JSON(), nullable=True))
    op.add_column("decisions", sa.Column("citations", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("decisions", "citations")
    op.drop_column("action_items", "citations")
