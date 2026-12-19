"""Alembic revision chain checks that do not require a live database."""

from pathlib import Path

VERSIONS = Path(__file__).resolve().parents[1] / "alembic" / "versions"


def _load_revision(path: Path) -> tuple[str, str | None]:
    namespace: dict[str, object] = {}
    exec(path.read_text(encoding="utf-8"), namespace)  # noqa: S102
    revision = namespace.get("revision")
    down_revision = namespace.get("down_revision")
    assert isinstance(revision, str)
    assert down_revision is None or isinstance(down_revision, str)
    return revision, down_revision


def test_migration_files_form_a_single_chain() -> None:
    files = sorted(VERSIONS.glob("*.py"))
    assert files
    revisions: dict[str, str | None] = {}
    for path in files:
        revision, down_revision = _load_revision(path)
        revisions[revision] = down_revision

    heads = [revision for revision, parent in revisions.items() if revision not in revisions.values()]
    roots = [revision for revision, parent in revisions.items() if parent is None]
    assert len(roots) == 1
    assert len(heads) == 1
    assert "d4e8f1a2b903" in revisions
    assert revisions["d4e8f1a2b903"] == "c3a91e7b4d20"

    seen: set[str] = set()
    current: str | None = heads[0]
    while current:
        assert current not in seen
        seen.add(current)
        current = revisions[current]
    assert seen == set(revisions)


def test_user_migration_stores_password_hash_column() -> None:
    source = (VERSIONS / "d4e8f1a2b903_app_users.py").read_text(encoding="utf-8")
    assert "password_hash" in source
    assert "app_users" in source
    assert "password =" not in source
