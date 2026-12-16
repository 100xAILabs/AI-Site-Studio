"""Offline checks for database isolation and backup safeguards."""
import os
from unittest.mock import Mock

import pytest

from app.core.config import settings
from scripts import backup_db


def test_commerce_tests_do_not_inherit_app_database():
    assert settings.COMMERCE_DATABASE_URL == os.environ.get("TEST_COMMERCE_DATABASE_URL", "")


@pytest.mark.parametrize("target", [
    "postgresql://localhost/studio",
    "postgresql://remote.invalid/studio_restore_test",
    "postgresql://localhost/studio_restore_test?host=remote.invalid",
])
def test_restore_rejects_non_scratch_targets(target):
    with pytest.raises(ValueError):
        backup_db._connection(target, scratch=True)


def test_restore_refuses_populated_database(monkeypatch, tmp_path):
    run = Mock(side_effect=["archive", "1"])
    monkeypatch.setattr(backup_db, "_run", run)
    with pytest.raises(ValueError, match="empty"):
        backup_db.verify_backup(tmp_path / "test.dump", "postgresql://localhost/empty_restore_test")
    assert run.call_count == 2


def test_failed_verification_keeps_last_good_backup(monkeypatch, tmp_path):
    good = tmp_path / "aisitestudio_20260101_000000Z.dump"
    good.write_bytes(b"verified")

    def simulate(tool, *args, env):
        assert tool == "pg_dump"
        assert "private-password" not in str(args)
        assert env["PGPASSWORD"] == "private-password"
        backup_db.Path(args[-1]).write_bytes(b"bad")

    monkeypatch.setattr(backup_db, "_run", simulate)
    monkeypatch.setattr(backup_db, "verify_backup", Mock(side_effect=RuntimeError("bad archive")))
    with pytest.raises(RuntimeError, match="bad archive"):
        backup_db.create_backup("postgresql://user:private-password@localhost/studio", tmp_path, 1)
    assert list(tmp_path.iterdir()) == [good]
    assert good.read_bytes() == b"verified"
