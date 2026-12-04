"""Initial schema for SwasthSaathi PWA backend.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-05
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0001_initial"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Tables match app.models.models; Base.metadata.create_all creates full schema cleanly
    from app.database import Base
    from app.models import models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)


def downgrade() -> None:
    from app.database import Base
    from app.models import models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
