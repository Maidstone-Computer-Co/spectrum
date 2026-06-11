"""Data models for projects and images. These are simple holders + basic CRUD."""

from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import sqlite3

from spectrum.db.schema import get_timestamp


@dataclass
class Project:
    """Project metadata holder."""

    id: Optional[int]
    name: str
    folder_path: str
    created_at: str
    updated_at: str
    conn: sqlite3.Connection  # Reference to DB connection for CRUD

    def save(self) -> None:
        """Update project metadata in DB."""
        self.updated_at = get_timestamp()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            UPDATE projects SET name = ?, folder_path = ?, updated_at = ?
            WHERE id = ?
            """,
            (self.name, self.folder_path, self.updated_at, self.id),
        )
        self.conn.commit()


@dataclass
class ImageRecord:
    """Image metadata holder."""

    id: Optional[int]
    project_id: int
    file_path: str
    exif_data: Optional[str]  # JSON-encoded EXIF
    current_stack_version: int
    pick_status: str
    rating: int
    created_at: str
    updated_at: str
    conn: sqlite3.Connection

    def save(self) -> None:
        """Update image metadata in DB."""
        self.updated_at = get_timestamp()
        cursor = self.conn.cursor()
        cursor.execute(
            """
            UPDATE images
            SET exif_data = ?, current_stack_version = ?, pick_status = ?, rating = ?, updated_at = ?
            WHERE id = ?
            """,
            (
                self.exif_data,
                self.current_stack_version,
                self.pick_status,
                self.rating,
                self.updated_at,
                self.id,
            ),
        )
        self.conn.commit()

    def set_library_metadata(self, *, pick_status: Optional[str] = None, rating: Optional[int] = None) -> None:
        """Update culling status and/or star rating for the image."""
        if pick_status is not None:
            if pick_status not in {"unreviewed", "picked", "dismissed"}:
                raise ValueError(f"Unknown pick status: {pick_status}")
            self.pick_status = pick_status
        if rating is not None:
            if rating < 0 or rating > 5:
                raise ValueError("Rating must be between 0 and 5")
            self.rating = rating
        self.save()

    def save_adjustments(self, adjustments: List[Dict[str, Any]], new_version: int) -> None:
        """
        Save full adjustment stack for a new version.

        Args:
            adjustments: List of adjustment dicts, each with "type" and "params"
            new_version: Version number (typically current_stack_version + 1)
        """
        cursor = self.conn.cursor()

        # INSERT each adjustment in sequence
        for sequence, adj_dict in enumerate(adjustments):
            import json

            cursor.execute(
                """
                INSERT INTO adjustments
                (image_id, stack_version, sequence, type, params, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    self.id,
                    new_version,
                    sequence,
                    adj_dict["type"],
                    json.dumps(adj_dict["params"]),
                    get_timestamp(),
                ),
            )

        # Update current version on image
        self.current_stack_version = new_version
        self.save()

    def load_adjustments(self) -> List[Dict[str, Any]]:
        """
        Load adjustment stack for the current stack version.

        Returns:
            List of adjustment dicts in sequence order.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT type, params FROM adjustments
            WHERE image_id = ? AND stack_version = ?
            ORDER BY sequence
            """,
            (self.id, self.current_stack_version),
        )

        import json

        adjustments = []
        for row in cursor.fetchall():
            adjustments.append({"type": row[0], "params": json.loads(row[1])})
        return adjustments

    def get_adjustment_history(self) -> List[int]:
        """
        Get list of all versions available for this image.

        Returns:
            Sorted list of stack_version numbers.
        """
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT DISTINCT stack_version FROM adjustments WHERE image_id = ? ORDER BY stack_version",
            (self.id,),
        )
        return [row[0] for row in cursor.fetchall()]
