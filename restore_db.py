"""Safe one-time SQLite database restore and verification helper for AgroPulse."""

import argparse
import os
import sqlite3
import tempfile
from typing import Dict


EXPECTED_TABLES = (
    "users",
    "crops",
    "soil_readings",
    "climate_readings",
    "irrigation_settings",
    "irrigation_logs",
    "crop_profiles",
    "alerts",
)


def get_table_counts(db_path: str) -> Dict[str, int]:
    """Return row counts for all known AgroPulse tables in a SQLite database."""
    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        existing = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            ).fetchall()
        }
        return {
            table: conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in EXPECTED_TABLES
            if table in existing
        }
    finally:
        conn.close()


def _verify_sqlite_integrity(db_path: str) -> None:
    conn = sqlite3.connect(db_path, timeout=30.0)
    try:
        result = conn.execute("PRAGMA integrity_check;").fetchone()
        if not result or result[0] != "ok":
            raise RuntimeError(f"SQLite integrity check failed for {db_path}: {result}")
    finally:
        conn.close()


def restore_sqlite_database(
    source_path: str,
    target_path: str,
    overwrite: bool = False,
) -> Dict[str, object]:
    """
    Safely copy an existing SQLite database (including users, password hashes,
    and agricultural telemetry) to target_path using SQLite's online backup API.

    By default (overwrite=False), if target_path already exists and is non-empty,
    this function refuses to overwrite it so production data is never lost.
    """
    if not source_path or not os.path.isfile(source_path):
        raise FileNotFoundError(f"Source database file not found: {source_path}")

    target_exists = os.path.exists(target_path) and os.path.getsize(target_path) > 0
    if target_exists and not overwrite:
        counts = get_table_counts(target_path)
        return {
            "restored": False,
            "reason": "Target database already exists; preserved existing production data.",
            "target_path": target_path,
            "counts": counts,
        }

    _verify_sqlite_integrity(source_path)

    target_dir = os.path.dirname(os.path.abspath(target_path))
    if target_dir:
        os.makedirs(target_dir, exist_ok=True)

    fd, tmp_target = tempfile.mkstemp(prefix=".restore_", suffix=".db", dir=target_dir)
    os.close(fd)
    try:
        src_conn = sqlite3.connect(source_path, timeout=30.0)
        dst_conn = sqlite3.connect(tmp_target, timeout=30.0)
        try:
            src_conn.backup(dst_conn)
            dst_conn.execute("PRAGMA journal_mode = WAL;")
            dst_conn.commit()
        finally:
            dst_conn.close()
            src_conn.close()

        _verify_sqlite_integrity(tmp_target)
        os.replace(tmp_target, target_path)
    except Exception:
        if os.path.exists(tmp_target):
            os.unlink(tmp_target)
        raise

    return {
        "restored": True,
        "reason": "Database restored safely via atomic SQLite backup.",
        "target_path": target_path,
        "counts": get_table_counts(target_path),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Safe one-time SQLite database restore/seed helper for Render Persistent Disk."
    )
    parser.add_argument(
        "--source",
        default=os.environ.get("RESTORE_DB_SOURCE", "backups/smart_agriculture_backup.db"),
        help="Path to source SQLite backup file (default: backups/smart_agriculture_backup.db).",
    )
    parser.add_argument(
        "--target",
        default=os.environ.get("DATABASE_PATH", "/var/data/smart_agriculture.db"),
        help="Target persistent SQLite path (default: /var/data/smart_agriculture.db).",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="Overwrite target even if it already exists (off by default to protect production data).",
    )
    args = parser.parse_args()

    result = restore_sqlite_database(args.source, args.target, overwrite=args.force)
    print(f"Restored: {result['restored']} | {result['reason']}")
    print(f"Target: {result['target_path']}")
    print(f"Table counts: {result['counts']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
