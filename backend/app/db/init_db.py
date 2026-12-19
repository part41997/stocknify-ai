"""Create schema objects and load seed data on an empty PostgreSQL database."""

from alembic import command
from alembic.config import Config

from app.core.logging import configure_logging, get_logger
from app.core.config import get_settings
from app.db.seed import seed_database

logger = get_logger(__name__)


def run_migrations() -> None:
    alembic_cfg = Config("alembic.ini")
    command.upgrade(alembic_cfg, "head")


def init_database(*, seed: bool = True) -> None:
    settings = get_settings()
    configure_logging(settings)
    logger.info("database_init_started")
    run_migrations()
    if seed:
        seed_database()
    logger.info("database_init_completed")


def main() -> None:
    init_database(seed=True)


if __name__ == "__main__":
    main()
