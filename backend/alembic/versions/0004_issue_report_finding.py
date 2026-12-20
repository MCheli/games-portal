"""issue reports: the agent's finding, polled from the dispatch bus (Dec 18 2026)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-18 13:20:00.000000

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('issue_reports', sa.Column('finding', sa.Text(), nullable=True))
    op.add_column('issue_reports', sa.Column('finding_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('issue_reports', 'finding_at')
    op.drop_column('issue_reports', 'finding')
