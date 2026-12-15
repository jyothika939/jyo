import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


DB_DIR = Path("database")
DB_PATH = DB_DIR / "code_review.db"


def get_connection(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path) if db_path is not None else DB_PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    return sqlite3.connect(path)


def initialize_database(db_path: str | Path | None = None) -> None:
    with closing(get_connection(db_path)) as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS reviews (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                filename TEXT NOT NULL,
                code TEXT NOT NULL,
                lines_of_code INTEGER NOT NULL,
                functions_count INTEGER NOT NULL,
                classes_count INTEGER NOT NULL,
                issues_count INTEGER NOT NULL,
                quality_score REAL NOT NULL,
                static_analysis TEXT,
                ai_review TEXT,
                created_at TEXT NOT NULL
            )
            """
        )
        connection.commit()


def save_review(
    filename: str,
    code: str,
    lines_of_code: int,
    functions_count: int,
    classes_count: int,
    issues_count: int,
    quality_score: float,
    static_analysis: str,
    ai_review: str,
    db_path: str | Path | None = None,
) -> int:
    with closing(get_connection(db_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO reviews (
                filename, code, lines_of_code, functions_count,
                classes_count, issues_count, quality_score,
                static_analysis, ai_review, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                filename,
                code,
                lines_of_code,
                functions_count,
                classes_count,
                issues_count,
                quality_score,
                static_analysis,
                ai_review,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        connection.commit()
        return int(cursor.lastrowid)


def get_reviews(db_path: str | Path | None = None) -> list[tuple[Any, ...]]:
    with closing(get_connection(db_path)) as connection:
        connection.row_factory = sqlite3.Row
        rows = connection.execute(
            """
            SELECT id, filename, lines_of_code, functions_count,
                   classes_count, issues_count, quality_score, created_at
            FROM reviews
            ORDER BY id DESC
            """
        ).fetchall()
        return [tuple(row) for row in rows]


def get_review(
    review_id: int,
    db_path: str | Path | None = None,
) -> tuple[Any, ...] | None:
    with closing(get_connection(db_path)) as connection:
        row = connection.execute(
            "SELECT * FROM reviews WHERE id = ?",
            (review_id,),
        ).fetchone()
        return tuple(row) if row is not None else None
