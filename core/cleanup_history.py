import json
import os
import sqlite3
from collections import Counter
from contextlib import closing
from datetime import datetime
from pathlib import Path


def get_database_path():

    base = Path(
        os.environ.get(
            "LOCALAPPDATA",
            str(Path.home() / "AppData" / "Local")
        )
    )

    folder = base / "PCOptimizer"

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    return folder / "cleanup_history.db"


def initialize_database():

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        connection.execute("""
            CREATE TABLE IF NOT EXISTS cleanup_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                processed INTEGER NOT NULL,
                skipped INTEGER NOT NULL,
                released_size INTEGER NOT NULL,
                exclusion_reasons TEXT NOT NULL
            )
        """)

        connection.commit()


def save_cleanup_history(report):

    initialize_database()

    created_at = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )

    processed = len(report["deleted"])

    skipped = len(report["skipped"])

    released_size = report["released_size"]

    reasons = Counter(
        file.get("reason", "Unknown reason")
        for file in report["skipped"]
    )

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        connection.execute("""
            INSERT INTO cleanup_history (
                created_at,
                processed,
                skipped,
                released_size,
                exclusion_reasons
            )
            VALUES (?, ?, ?, ?, ?)
        """, (
            created_at,
            processed,
            skipped,
            released_size,
            json.dumps(dict(reasons))
        ))

        connection.commit()


def get_cleanup_history():

    initialize_database()

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        connection.row_factory = sqlite3.Row

        rows = connection.execute("""
            SELECT *
            FROM cleanup_history
            ORDER BY id DESC
        """).fetchall()

        return [
            dict(row)
            for row in rows
        ]


def get_cleanup_statistics():

    initialize_database()

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        row = connection.execute("""
            SELECT
                COUNT(*),
                COALESCE(SUM(processed), 0),
                COALESCE(SUM(skipped), 0),
                COALESCE(SUM(released_size), 0)
            FROM cleanup_history
        """).fetchone()

        return {
            "total_cleanups": row[0],
            "total_processed": row[1],
            "total_skipped": row[2],
            "total_released": row[3]
        }
