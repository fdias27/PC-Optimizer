import os
import re
import sqlite3
import subprocess
from core.windows_tools import SYSTEM
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

GUID_PATTERN = (
    r"[0-9a-fA-F]{8}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{12}"
)

POWER_PLAN_NAMES = {
    "381b4222-f694-41f0-9685-ff5bb260df2e": "Balanced",
    "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c": "High Performance",
    "a1841308-3541-4fab-bc81-f71556f20b4a": "Power Saver",
}


def run_powercfg(*arguments):

    executable = SYSTEM / "powercfg.exe"

    result = subprocess.run(
        [str(executable), *arguments],
        capture_output=True,
        encoding="oem",
        errors="replace",
        timeout=10,
        creationflags=subprocess.CREATE_NO_WINDOW
    )

    if result.returncode != 0:

        raise OSError(
            result.stderr.strip()
            or result.stdout.strip()
            or f"powercfg error: {result.returncode}"
        )

    return result.stdout


def get_power_plans():

    output = run_powercfg("/list")

    active_output = run_powercfg(
        "/getactivescheme"
    )

    active_match = re.search(
        GUID_PATTERN,
        active_output
    )

    if not active_match:

        raise ValueError(
            "Active power plan could not be identified."
        )

    active_guid = active_match.group().lower()

    plans = []

    for line in output.splitlines():

        match = re.search(
            rf"({GUID_PATTERN})\s*\((.*)\)\s*\*?\s*$",
            line
        )

        if not match:
            continue

        guid = match.group(1).lower()

        plans.append({

            "guid": guid,

            "name": match.group(2),

            "display_name": POWER_PLAN_NAMES.get(
                guid,
                match.group(2)
            ),

            "active": guid == active_guid

        })

    if not any(
        plan["active"]
        for plan in plans
    ):

        raise ValueError(
            "Active plan not found in the plan list."
        )

    return {
        "active_guid": active_guid,
        "plans": plans
    }


def set_power_plan(guid, *, restore_id=None):
    from uuid import uuid4
    with closing(history_db()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        previous, names = _validate_change(db, guid, restore_id)
        guid = guid.lower()
        result = dict(previous_guid=previous, active_guid=guid, changed=previous != guid)
        if previous == guid:
            return result
        token = uuid4().hex
        db.execute("INSERT OR REPLACE INTO pending VALUES (1, ?)", (token,))
        db.commit()
        run_powercfg("/setactive", guid)
        if get_power_plans()["active_guid"] != guid:
            raise RuntimeError("Could not confirm the active power plan.")
        try:
            if db.execute("DELETE FROM pending WHERE token=?", (token,)).rowcount != 1:
                raise sqlite3.DatabaseError("Another change was started.")
            db.execute("INSERT INTO changes (stamp,before_id,after_id,old_name,new_name,action) VALUES (?,?,?,?,?,?)",
                       (datetime.now(timezone.utc).isoformat(), previous, guid,
                        names[previous], names[guid], "Restore" if restore_id is not None else "Activate"))
            db.commit()
        except sqlite3.Error as exc:
            db.rollback()
            result["warning"] = f"Plan changed, but history could not be saved. {exc}"
        return result


def _validate_change(db, guid, restore_id):

    if not isinstance(guid, str) or not re.fullmatch(
        GUID_PATTERN, guid
    ):

        raise ValueError("Invalid power plan GUID.")

    guid = guid.lower()

    data = get_power_plans()

    previous = data["active_guid"]
    names = {p["guid"]: p["display_name"] for p in data["plans"]}
    if restore_id is not None:
        if db.execute("SELECT 1 FROM pending").fetchone():
            raise ValueError("Incomplete history. Select a plan manually.")
        last = db.execute("SELECT * FROM changes ORDER BY id DESC LIMIT 1").fetchone()
        if (not last or last["id"] != restore_id or last["after_id"] != previous
                or last["before_id"] != guid):
            raise ValueError("The plan or history changed. Refresh and try again.")

    if not any(
        p["guid"] == guid
        for p in data["plans"]
    ):

        raise ValueError("Power plan unavailable.")

    return previous, names


def history_db():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PCOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "power_history.db")
    db.row_factory = sqlite3.Row
    db.execute("CREATE TABLE IF NOT EXISTS pending (id INTEGER PRIMARY KEY, token TEXT)")
    db.execute("""CREATE TABLE IF NOT EXISTS changes (
        id INTEGER PRIMARY KEY, stamp TEXT, before_id TEXT, after_id TEXT,
        old_name TEXT, new_name TEXT, action TEXT)""")
    return db


def history_state():
    with closing(history_db()) as db:
        db.execute("BEGIN")
        rows = [dict(row) for row in db.execute("SELECT * FROM changes ORDER BY id DESC LIMIT 100")]
        return rows, bool(db.execute("SELECT 1 FROM pending").fetchone())


def power_history():
    return history_state()[0]
