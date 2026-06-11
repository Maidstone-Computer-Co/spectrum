"""Database schema for Spectrum projects."""

import sqlite3
from datetime import datetime, timezone


def init_schema(conn: sqlite3.Connection) -> None:
    """
    Initialize database schema. Idempotent — safe to call on existing DB.

    Creates three tables:
    - projects: Project metadata
    - images: Images within a project, including library culling metadata
    - adjustments: Stack versions and individual adjustments per image
    """
    # Configure SQLite for reliability and cross-platform compatibility
    conn.execute("PRAGMA journal_mode=WAL")  # Write-Ahead Logging for safer concurrent access
    conn.execute("PRAGMA synchronous=NORMAL")  # Balance safety and performance
    conn.execute("PRAGMA foreign_keys=ON")  # Enforce foreign key constraints

    cursor = conn.cursor()

    # projects table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            folder_path TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    # images table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS images (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id INTEGER NOT NULL,
            file_path TEXT NOT NULL,
            exif_data TEXT,
            current_stack_version INTEGER NOT NULL DEFAULT 0,
            pick_status TEXT NOT NULL DEFAULT 'unreviewed',
            rating INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
        )
        """
    )
    _ensure_column(conn, "images", "pick_status", "TEXT NOT NULL DEFAULT 'unreviewed'")
    _ensure_column(conn, "images", "rating", "INTEGER NOT NULL DEFAULT 0")

    # adjustments table
    cursor.execute(
        """
        CREATE TABLE IF NOT EXISTS adjustments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            image_id INTEGER NOT NULL,
            stack_version INTEGER NOT NULL,
            sequence INTEGER NOT NULL,
            type TEXT NOT NULL,
            params TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (image_id) REFERENCES images(id) ON DELETE CASCADE,
            UNIQUE (image_id, stack_version, sequence)
        )
        """
    )

    conn.commit()


def _ensure_column(
    conn: sqlite3.Connection, table_name: str, column_name: str, column_definition: str
) -> None:
    """Add a column to an existing table when opening an older project DB."""
    cursor = conn.cursor()
    cursor.execute(f"PRAGMA table_info({table_name})")
    existing_columns = {row[1] for row in cursor.fetchall()}
    if column_name not in existing_columns:
        cursor.execute(f"ALTER TABLE {table_name} ADD COLUMN {column_name} {column_definition}")


def get_timestamp() -> str:
    """Return current ISO 8601 timestamp (UTC)."""
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
