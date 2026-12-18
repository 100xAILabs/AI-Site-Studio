from contextlib import asynccontextmanager
from types import SimpleNamespace

import pytest

from app.core import commerce_database


@pytest.mark.asyncio
@pytest.mark.parametrize("dialect", ["postgresql", "sqlite"])
async def test_schema_creation_uses_transaction_lock_on_postgres(monkeypatch, dialect):
    events = []

    async def execute(statement):
        events.append(str(statement))

    async def run_sync(callback):
        events.append("create_all")

    @asynccontextmanager
    async def begin():
        events.append("begin")
        yield SimpleNamespace(dialect=SimpleNamespace(name=dialect), execute=execute, run_sync=run_sync)
        events.append("commit")

    monkeypatch.setattr(commerce_database, "commerce_engine", SimpleNamespace(begin=begin))
    await commerce_database.init_commerce_db()
    expected = ["begin"]
    if dialect == "postgresql":
        expected.append("SELECT pg_advisory_xact_lock(7812901401)")
    assert events == expected + ["create_all", "commit"]
