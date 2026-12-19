"""SQLAlchemy declarative base and model imports for Alembic."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Shared declarative base for all ORM models."""


def import_models() -> None:
    """Import model modules so metadata is populated for migrations."""

    from app import models as _models  # noqa: F401
