"""Back up PostgreSQL. Optionally restore into an empty local *_restore_test database."""
from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

ROOT_DIR = Path(__file__).resolve().parents[1]


def _tool(name: str) -> str:
    binary = shutil.which(name)
    if binary:
        return binary
    bundled = ROOT_DIR / "pgsql" / "pgsql" / "bin" / (name + ".exe")
    if bundled.is_file():
        return str(bundled)
    raise RuntimeError(f"{name} unavailable. Install the PostgreSQL client tools.")


def _connection(url: str, *, scratch=False) -> dict[str, str]:
    db = urlsplit(url)
    name = unquote(db.path.lstrip("/"))
    if db.scheme not in ("postgresql+asyncpg", "postgresql", "postgres") or not db.hostname or not name:
        raise ValueError("Expected a PostgreSQL URL with a host and database.")
    if scratch and (db.hostname not in {"127.0.0.1", "localhost", "::1"}
                    or not re.fullmatch(r"[a-zA-Z0-9_]+_restore_test", name) or db.query):
        raise ValueError("Restore requires an empty loopback database ending in _restore_test, without URL options.")
    if "=" in name or "/" in name:
        raise ValueError("Expected a plain database name.")
    env = {**os.environ, "PGDATABASE": name, "PGHOST": db.hostname,
           "PGPORT": str(db.port or 5432), "PGCONNECT_TIMEOUT": "10"}
    env.pop("PGHOSTADDR", None)
    if db.username:
        env["PGUSER"] = unquote(db.username)
    if db.password:
        env["PGPASSWORD"] = unquote(db.password)
    for key, value in parse_qsl(db.query):
        if key not in {"sslmode", "sslcert", "sslkey", "sslrootcert", "ssl"}:
            raise ValueError("Unsupported database URL option for backup.")
        env["PGSSLMODE" if key == "ssl" else "PG" + key.upper()] = value
    return env


def _run(tool, *args, env=None):
    result = subprocess.run([_tool(tool), *args], env=env, capture_output=True, text=True,
                            encoding="utf-8", errors="replace")
    if result.returncode:
        raise RuntimeError(f"{tool} failed (exit {result.returncode}). Check connectivity, permissions and client version.")
    return result.stdout.strip()


def verify_backup(dump_path: Path, target_db_url: str | None = None) -> None:
    if not _run("pg_restore", "--list", str(dump_path)):
        raise RuntimeError("Empty archive listing")
    if target_db_url:
        env = _connection(target_db_url, scratch=True)
        query = "SELECT count(*) FROM pg_class WHERE relnamespace::regnamespace::text NOT LIKE 'pg_%' AND relnamespace::regnamespace::text <> 'information_schema'"
        if _run("psql", "-XAtw", "-c", query, env=env) != "0":
            raise ValueError("The scratch database must be empty.")
        _run("pg_restore", "--single-transaction", "--exit-on-error", "--no-owner", "--no-acl",
             "-w", "-d", env["PGDATABASE"], str(dump_path), env=env)


def create_backup(db_url: str, output_dir: Path, keep_last: int = 14, *, prefix="aisitestudio",
                  target=None) -> Path:
    if keep_last < 1:
        raise ValueError("Retention count must be positive.")
    env = _connection(db_url)
    if target:
        dest = _connection(target, scratch=True)
        if env["PGDATABASE"] == dest["PGDATABASE"]:
            raise ValueError("Source and restore databases must be distinct.")
    output_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%fZ")
    final = output_dir / f"{prefix}_{stamp}.dump"
    temp = final.with_suffix(".partial")
    try:
        _run("pg_dump", "-w", "-Fc", "-f", str(temp), env=env)
        verify_backup(temp, target)
        temp.replace(final)
    finally:
        temp.unlink(missing_ok=True)
    archives = sorted(output_dir.glob(f"{prefix}_[0-9]*.dump"), reverse=True)
    for stale in archives[keep_last:]:
        stale.unlink()
    return final


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=ROOT_DIR / "backups")
    parser.add_argument("--keep-last", type=int, default=14)
    parser.add_argument("--verify-restore", action="store_true", help="Check archive listing (now always performed)")
    parser.add_argument("--target-db-url", default=os.getenv("RESTORE_TEST_URL"))
    parser.add_argument("--all", action="store_true", help="Include separate commerce database")
    parser.add_argument("--daily", action="store_true")
    args = parser.parse_args()
    if args.target_db_url and (args.daily or args.all or not args.verify_restore):
        parser.error("Use --target-db-url with a single --verify-restore run.")
    os.umask(0o077)
    primary = os.getenv("DATABASE_URL")
    commerce = os.getenv("COMMERCE_DATABASE_URL")
    if not primary:
        sys.path.insert(0, str(ROOT_DIR))
        from app.core.config import settings
        primary, commerce = settings.DATABASE_URL, settings.COMMERCE_DATABASE_URL
    sources = {"aisitestudio": primary}
    if args.all:
        if not commerce or commerce == primary:
            parser.error("Set a separate commerce database URL for --all.")
        sources["commerce"] = commerce
    while True:
        for prefix, url in sources.items():
            dump = create_backup(url, args.output_dir, args.keep_last, prefix=prefix, target=args.target_db_url)
            print(f"Verified {dump.name} ({dump.stat().st_size} bytes)")
        if not args.daily:
            break
        (args.output_dir / ".verified").touch()
        time.sleep(86400)


if __name__ == "__main__":
    main()
