"""who added an item and who checked it off, so the stats credit the person who did it and not the owner of the list

Existing items have neither (nobody recorded it); the stats treat a missing author as the list's owner.

Revision ID: q2b3c4d5e6f7
Revises: p1a2b3c4d5e6
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "q2b3c4d5e6f7"
down_revision: Union[str, Sequence[str], None] = "p1a2b3c4d5e6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.add_column(sa.Column("created_by_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("done_by_id", sa.Integer(), nullable=True))
        batch_op.create_foreign_key("fk_items_created_by_id_users", "users", ["created_by_id"], ["id"])
        batch_op.create_foreign_key("fk_items_done_by_id_users", "users", ["done_by_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("items") as batch_op:
        batch_op.drop_constraint("fk_items_done_by_id_users", type_="foreignkey")
        batch_op.drop_constraint("fk_items_created_by_id_users", type_="foreignkey")
        batch_op.drop_column("done_by_id")
        batch_op.drop_column("created_by_id")
