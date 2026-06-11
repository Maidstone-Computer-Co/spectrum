"""ProjectDB: SQLite-backed project manager singleton."""

import sqlite3
import platform
from pathlib import Path
from typing import Optional

from spectrum.db.schema import init_schema, get_timestamp
from spectrum.db.models import Project, ImageRecord


class ProjectDB:
    """
    Manages SQLite project database.

    Singleton pattern: one connection per app instance.
    Handles transactions, CRUD for projects and images.
    """

    _instance: Optional["ProjectDB"] = None

    def __new__(cls) -> "ProjectDB":
        """Enforce singleton."""
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        """Initialize (only once per process)."""
        if self._initialized:
            return
        self.conn: Optional[sqlite3.Connection] = None
        self._initialized = True

    @staticmethod
    def _configure_connection(conn: sqlite3.Connection) -> None:
        """
        Configure SQLite connection for reliability and cross-platform compatibility.

        - WAL mode: Better concurrent access and crash recovery
        - Foreign keys: Enforce referential integrity
        - Synchronous normal: Balance between safety and performance
        """
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        conn.execute("PRAGMA foreign_keys=ON")

    @staticmethod
    def default_library_path() -> Path:
        """Return the global library database path."""
        if platform.system() == "Windows":
            config_dir = Path.home() / "AppData" / "Roaming" / ".spectrum"
        else:
            config_dir = Path.home() / ".spectrum"
        return config_dir / "library.sqlite"

    def open_library(self, db_path: Optional[str] = None) -> Project:
        """Open or create the global Spectrum library database."""
        path = Path(db_path).resolve() if db_path else self.default_library_path()
        path.parent.mkdir(parents=True, exist_ok=True)

        self.conn = sqlite3.connect(str(path))
        self._configure_connection(self.conn)
        init_schema(self.conn)

        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, folder_path, created_at, updated_at FROM projects LIMIT 1")
        row = cursor.fetchone()
        if row:
            return Project(
                id=row[0],
                name=row[1],
                folder_path=row[2],
                created_at=row[3],
                updated_at=row[4],
                conn=self.conn,
            )

        now = get_timestamp()
        cursor.execute(
            """
            INSERT INTO projects (name, folder_path, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            ("Library", "", now, now),
        )
        self.conn.commit()
        return Project(
            id=cursor.lastrowid,
            name="Library",
            folder_path="",
            created_at=now,
            updated_at=now,
            conn=self.conn,
        )

    def create(self, folder_path: str, name: Optional[str] = None) -> Project:
        """
        Create new project in folder with .spectrum SQLite file.

        Args:
            folder_path: Directory to store .spectrum file
            name: Project name (defaults to folder basename)

        Returns:
            New Project instance

        Raises:
            FileExistsError: If .spectrum already exists in folder
        """
        path = Path(folder_path)
        db_file = path / ".spectrum"

        if db_file.exists():
            raise FileExistsError(f"Project already exists: {db_file}")

        # Create and initialize DB
        self.conn = sqlite3.connect(str(db_file))
        self._configure_connection(self.conn)
        init_schema(self.conn)

        # Insert project record
        project_name = name or path.name
        now = get_timestamp()

        cursor = self.conn.cursor()
        cursor.execute(
            """
            INSERT INTO projects (name, folder_path, created_at, updated_at)
            VALUES (?, ?, ?, ?)
            """,
            (project_name, str(path.resolve()), now, now),
        )
        self.conn.commit()

        project_id = cursor.lastrowid

        return Project(
            id=project_id,
            name=project_name,
            folder_path=str(path.resolve()),
            created_at=now,
            updated_at=now,
            conn=self.conn,
        )

    def open(self, db_path: str) -> Project:
        """
        Open existing project database.

        Args:
            db_path: Path to .spectrum SQLite file

        Returns:
            Project instance with all metadata loaded

        Raises:
            FileNotFoundError: If database doesn't exist
        """
        path = Path(db_path).resolve()
        if not path.exists():
            raise FileNotFoundError(f"Database not found: {db_path}")

        self.conn = sqlite3.connect(str(path))
        self._configure_connection(self.conn)
        init_schema(self.conn)

        # Load project metadata (assume single project per DB file)
        cursor = self.conn.cursor()
        cursor.execute("SELECT id, name, folder_path, created_at, updated_at FROM projects LIMIT 1")
        row = cursor.fetchone()

        if not row:
            raise ValueError("No project found in database")

        return Project(
            id=row[0],
            name=row[1],
            folder_path=row[2],
            created_at=row[3],
            updated_at=row[4],
            conn=self.conn,
        )

    def add_image(
        self, project_id: int, file_path: str, exif_data: Optional[str] = None
    ) -> ImageRecord:
        """
        Add image to project (or get existing if already added).

        Args:
            project_id: Project ID
            file_path: Absolute path to JPEG file
            exif_data: Optional JSON-encoded EXIF metadata

        Returns:
            ImageRecord instance
        """
        if not self.conn:
            raise RuntimeError("No project open")

        cursor = self.conn.cursor()

        # Check if image already in project
        cursor.execute(
            "SELECT id, current_stack_version FROM images WHERE project_id = ? AND file_path = ?",
            (project_id, file_path),
        )
        existing = cursor.fetchone()

        if existing:
            # Return existing record
            return self.get_image(existing[0])

        # Insert new image record
        now = get_timestamp()
        cursor.execute(
            """
            INSERT INTO images (
                project_id, file_path, exif_data, current_stack_version,
                pick_status, rating, created_at, updated_at
            )
            VALUES (?, ?, ?, 0, 'unreviewed', 0, ?, ?)
            """,
            (project_id, file_path, exif_data, now, now),
        )
        self.conn.commit()

        image_id = cursor.lastrowid

        return ImageRecord(
            id=image_id,
            project_id=project_id,
            file_path=file_path,
            exif_data=exif_data,
            current_stack_version=0,
            pick_status="unreviewed",
            rating=0,
            created_at=now,
            updated_at=now,
            conn=self.conn,
        )

    def get_image(self, image_id: int) -> ImageRecord:
        """
        Load image record by ID.

        Args:
            image_id: Image ID in DB

        Returns:
            ImageRecord instance

        Raises:
            ValueError: If image not found
        """
        if not self.conn:
            raise RuntimeError("No project open")

        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT
                id, project_id, file_path, exif_data, current_stack_version,
                pick_status, rating, created_at, updated_at
            FROM images WHERE id = ?
            """,
            (image_id,),
        )
        row = cursor.fetchone()

        if not row:
            raise ValueError(f"Image not found: {image_id}")

        return ImageRecord(
            id=row[0],
            project_id=row[1],
            file_path=row[2],
            exif_data=row[3],
            current_stack_version=row[4],
            pick_status=row[5],
            rating=row[6],
            created_at=row[7],
            updated_at=row[8],
            conn=self.conn,
        )

    def get_project_images(self, project_id: int) -> list[ImageRecord]:
        """
        Get all images in a project.

        Args:
            project_id: Project ID

        Returns:
            List of ImageRecord instances
        """
        if not self.conn:
            raise RuntimeError("No project open")

        cursor = self.conn.cursor()
        cursor.execute(
            """
            SELECT
                id, project_id, file_path, exif_data, current_stack_version,
                pick_status, rating, created_at, updated_at
            FROM images WHERE project_id = ? ORDER BY created_at
            """,
            (project_id,),
        )

        images = []
        for row in cursor.fetchall():
            images.append(
                ImageRecord(
                    id=row[0],
                    project_id=row[1],
                    file_path=row[2],
                    exif_data=row[3],
                    current_stack_version=row[4],
                    pick_status=row[5],
                    rating=row[6],
                    created_at=row[7],
                    updated_at=row[8],
                    conn=self.conn,
                )
            )
        return images

    def find_images(
        self,
        project_id: int,
        *,
        exact_rating: Optional[int] = None,
        min_rating: Optional[int] = None,
        pick_status: Optional[str] = None,
        folder_path: Optional[str] = None,
        edited: Optional[bool] = None,
    ) -> list[ImageRecord]:
        """
        Find project images by library metadata.

        Args:
            project_id: Project ID
            exact_rating: Optional exact star rating
            min_rating: Optional lower bound for rating
            pick_status: Optional culling state
            folder_path: Optional folder prefix to constrain results
            edited: Optional edited/unmodified filter
        """
        if not self.conn:
            raise RuntimeError("No project open")

        clauses = ["project_id = ?"]
        params: list[object] = [project_id]

        if exact_rating is not None:
            clauses.append("rating = ?")
            params.append(exact_rating)
        if min_rating is not None:
            clauses.append("rating >= ?")
            params.append(min_rating)
        if pick_status is not None:
            clauses.append("pick_status = ?")
            params.append(pick_status)
        if folder_path is not None:
            folder = str(Path(folder_path))
            clauses.append("(file_path = ? OR file_path LIKE ?)")
            params.extend([folder, f"{folder}/%"])
        if edited is True:
            clauses.append("current_stack_version > 0")
        elif edited is False:
            clauses.append("current_stack_version = 0")

        cursor = self.conn.cursor()
        cursor.execute(
            f"""
            SELECT
                id, project_id, file_path, exif_data, current_stack_version,
                pick_status, rating, created_at, updated_at
            FROM images
            WHERE {" AND ".join(clauses)}
            ORDER BY rating DESC, updated_at DESC, created_at DESC
            """,
            params,
        )

        return [
            ImageRecord(
                id=row[0],
                project_id=row[1],
                file_path=row[2],
                exif_data=row[3],
                current_stack_version=row[4],
                pick_status=row[5],
                rating=row[6],
                created_at=row[7],
                updated_at=row[8],
                conn=self.conn,
            )
            for row in cursor.fetchall()
        ]

    def count_images(
        self,
        project_id: int,
        *,
        exact_rating: Optional[int] = None,
        min_rating: Optional[int] = None,
        pick_status: Optional[str] = None,
        folder_path: Optional[str] = None,
        edited: Optional[bool] = None,
    ) -> int:
        """Count project images matching the same filters as find_images."""
        return len(
            self.find_images(
                project_id,
                exact_rating=exact_rating,
                min_rating=min_rating,
                pick_status=pick_status,
                folder_path=folder_path,
                edited=edited,
            )
        )

    def close(self) -> None:
        """Close database connection and commit any pending changes."""
        if self.conn:
            self.conn.commit()
            self.conn.close()
            self.conn = None

    def __del__(self):
        """Ensure connection is closed on cleanup."""
        self.close()
