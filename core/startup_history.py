import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path


def get_database_path():

    folder = (
        Path(os.environ["LOCALAPPDATA"])
        / "PCOptimizer"
    )

    folder.mkdir(
        parents=True,
        exist_ok=True
    )

    return folder / "startup_history.db"


def startup_identity(entry):

    data = [
        entry["scope"],
        entry["registry_path"].casefold(),
        entry["view"],
        entry["value_name"].casefold(),
        entry["value_type"],
        entry["command"],
        entry.get("executable"),
    ]

    return hashlib.sha256(
        json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()


def initialize_database(connection):

    connection.execute("""

        CREATE TABLE IF NOT EXISTS startup_history (

            id INTEGER PRIMARY KEY AUTOINCREMENT,

            created_at TEXT NOT NULL,

            display_name TEXT NOT NULL,

            value_name TEXT NOT NULL,

            identity TEXT NOT NULL,

            previous_status TEXT NOT NULL,

            new_status TEXT NOT NULL
        )

    """)


def save_startup_history(entry, new_status):

    if entry["status"] not in (
        "Enabled",
        "Disabled"
    ):
        raise ValueError(
            "Invalid previous status"
        )

    if new_status not in (
        "Enabled",
        "Disabled"
    ):
        raise ValueError(
            "Invalid new status"
        )

    if entry["status"] == new_status:
        return

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        initialize_database(connection)

        connection.execute("""

            INSERT INTO startup_history (

                created_at,
                display_name,
                value_name,
                identity,
                previous_status,
                new_status

            )

            VALUES (?, ?, ?, ?, ?, ?)

        """, (

            datetime.now().astimezone().isoformat(
                timespec="seconds"
            ),

            entry["display_name"],
            entry["value_name"],
            startup_identity(entry),
            entry["status"],
            new_status

        ))

        connection.commit()


def get_startup_history():

    with closing(
        sqlite3.connect(get_database_path())
    ) as connection:

        initialize_database(connection)
        connection.commit()

        connection.row_factory = sqlite3.Row

        rows = connection.execute("""

            SELECT *
            FROM startup_history
            ORDER BY id DESC

        """).fetchall()

        return [
            dict(row)
            for row in rows
        ]


def get_restore_entry(record):

    from core.startup_manager import (
        get_startup_inventory,
        get_startup_protection
    )

    latest = next(
        (
            row
            for row in get_startup_history()
            if row["value_name"].casefold()
            == record["value_name"].casefold()
        ),
        None
    )

    if latest is None or latest != record:

        raise ValueError(
            "Only the latest change can be restored."
        )

    if (
        record["previous_status"] not in (
            "Enabled",
            "Disabled"
        )
        or record["new_status"] not in (
            "Enabled",
            "Disabled"
        )
        or record["previous_status"]
        == record["new_status"]
    ):

        raise ValueError(
            "Invalid history record."
        )

    result = get_startup_inventory()

    matches = [
        entry
        for entry in result["entries"]
        if not get_startup_protection(entry)
        and startup_identity(entry)
        == record["identity"]
    ]

    if len(matches) != 1:

        raise ValueError(
            "Original entry not found, "
            "changed or protected."
        )

    entry = matches[0]

    if entry["status"] != record["new_status"]:

        raise ValueError(
            "Startup status has changed. "
            "Restore blocked."
        )

    return entry
