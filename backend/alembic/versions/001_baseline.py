"""Baseline schema — creates all tables from SQLAlchemy models."""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import op

revision = "001_baseline"
down_revision = None
branch_labels = None
depends_on = None

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from database.db import Base  # noqa: E402


def upgrade() -> None:
    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
