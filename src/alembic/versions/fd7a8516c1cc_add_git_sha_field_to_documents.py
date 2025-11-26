"""Add git_sha field to documents

Revision ID: fd7a8516c1cc
Revises:
Create Date: 2025-11-26 19:10:58.996535

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "fd7a8516c1cc"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Add git_sha column to documents table
    op.add_column(
        "documents", sa.Column("git_sha", sa.String(length=64), nullable=True)
    )
    op.create_index(
        op.f("ix_documents_git_sha"), "documents", ["git_sha"], unique=False
    )


def downgrade() -> None:
    # Remove git_sha column from documents table
    op.drop_index(op.f("ix_documents_git_sha"), table_name="documents")
    op.drop_column("documents", "git_sha")
