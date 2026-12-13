import json
import os
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path

import psutil

from core.performance_manager import get_power_plans, history_state, set_power_plan
from core.power_recommendation import BALANCED, HIGH, SAVER

PLANS = {"Balanced": BALANCED, "High Performance": HIGH, "Power Saver": SAVER}


def now():
    return datetime.now(timezone.utc).isoformat()


def database():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PCOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "gaming_sessions.db")
    db.row_factory = sqlite3.Row
    db.execute("""CREATE TABLE IF NOT EXISTS sessions(
        id INTEGER PRIMARY KEY, game_id TEXT, name TEXT, started TEXT, ended TEXT,
        previous TEXT, target TEXT, power_id INTEGER, outcome TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS priorities(
        session_id INTEGER, pid INTEGER, created REAL, boot REAL,
        executable TEXT, original INTEGER, applied INTEGER, state TEXT,
        PRIMARY KEY(session_id,pid,created))""")
    db.execute("""CREATE TABLE IF NOT EXISTS session_watch(
        session_id INTEGER PRIMARY KEY, executable TEXT, identities TEXT)""")
    return db


def read_watch(session_id):
    with closing(database()) as db:
        row = db.execute("SELECT executable,identities FROM session_watch WHERE session_id=?", (session_id,)).fetchone()
        return (row["executable"], json.loads(row["identities"])) if row else (None, [])


def save_watch(session_id, executable, identities):
    with closing(database()) as db, db:
        if db.execute("SELECT 1 FROM sessions WHERE id=? AND ended IS NULL", (session_id,)).fetchone():
            db.execute("INSERT OR REPLACE INTO session_watch VALUES(?,?,?)", (session_id, executable, json.dumps(identities)))


def current_session():
    with closing(database()) as db:
        row = db.execute("SELECT * FROM sessions WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()
        return dict(row) if row else None


def session_history():
    with closing(database()) as db:
        rows = [dict(row) for row in db.execute("SELECT * FROM sessions ORDER BY id DESC")]
    plans = {guid: name for name, guid in PLANS.items()}
    total = 0
    completed = 0
    for row in rows:
        elapsed = None
        if row["ended"]:
            try:
                elapsed = (datetime.fromisoformat(row["ended"]) - datetime.fromisoformat(row["started"])).total_seconds()
                if elapsed < 0:
                    elapsed = None
            except (ValueError, TypeError):
                pass
        row["seconds"] = elapsed
        row["plan_name"] = plans.get(row["target"], row["target"] or "Unknown")
        if elapsed is not None:
            total += elapsed
            completed += 1
    return {"rows": rows[:100], "count": len(rows), "completed": completed,
            "seconds": total, "games": len({r["game_id"] for r in rows})}


def start_session(game, goal):
    if game.get("auxiliary") or game.get("missing"):
        raise ValueError("This entry cannot start a gaming session.")
    plans = get_power_plans()
    previous = plans["active_guid"]
    if goal == "Keep current plan":
        target = previous
    elif goal in PLANS:
        target = PLANS[goal]
    else:
        raise ValueError("Invalid profile.")
    if target not in {p["guid"] for p in plans["plans"]}:
        raise ValueError("Selected power plan is not available.")
    with closing(database()) as db:
        db.execute("BEGIN IMMEDIATE")
        if db.execute("SELECT 1 FROM sessions WHERE ended IS NULL").fetchone():
            raise ValueError("End the existing gaming session first.")
        record = db.execute("INSERT INTO sessions(game_id,name,started,previous,target,outcome) VALUES(?,?,?,?,?,?)",
                            (game["id"], game["name"], now(), previous, target, "Pending")).lastrowid
        db.commit()
        if target == previous:
            db.execute("UPDATE sessions SET outcome='Active' WHERE id=?", (record,))
            db.commit()
            return "Session started. Power plan unchanged."
        result = set_power_plan(target)
        history, pending = history_state()
        latest = history[0] if history else None
        if (not result.get("warning") and result["previous_guid"] == previous and result["changed"]
                and not pending and latest and latest["before_id"] == previous and latest["after_id"] == target):
            db.execute("UPDATE sessions SET power_id=?,outcome='Active' WHERE id=?", (latest["id"], record))
            db.commit()
            return "Session started. Power plan changed."
        return "Power history could not be confirmed. End the session to review the current plan."


def end_session():
    with closing(database()) as db:
        db.execute("BEGIN IMMEDIATE")
        session = db.execute("SELECT * FROM sessions WHERE ended IS NULL ORDER BY id DESC LIMIT 1").fetchone()
        if session is None:
            raise ValueError("No active gaming session.")
        restore_priorities(db, session["id"])
        active = get_power_plans()["active_guid"]
        outcome = "Unchanged"
        if session["previous"] != session["target"]:
            if active != session["target"]:
                outcome = "External plan kept"
            else:
                history, pending = history_state()
                if pending or not history or history[0]["id"] != session["power_id"]:
                    outcome = "Uncertain plan kept"
                else:
                    result = set_power_plan(session["previous"], restore_id=session["power_id"])
                    outcome = "Restored (history warning)" if result.get("warning") else "Restored"
        db.execute("UPDATE sessions SET ended=?,outcome=? WHERE id=?", (now(), outcome, session["id"]))
        db.commit()
        return outcome


def normalized(path):
    return os.path.normcase(os.path.abspath(path))


def boost_game(game):
    executable = game.get("executable")
    if not executable or not Path(executable).is_file() or game.get("auxiliary"):
        raise ValueError("Associate a valid game executable in Game Details first.")
    user = psutil.Process().username().casefold()
    target = psutil.ABOVE_NORMAL_PRIORITY_CLASS
    changed = 0
    skipped = 0
    with closing(database()) as db:
        db.execute("BEGIN IMMEDIATE")
        session = db.execute("SELECT * FROM sessions WHERE ended IS NULL").fetchone()
        if not session or session["game_id"] != game["id"] or session["outcome"] != "Active":
            raise ValueError("Start an active session for this game first.")
        session_id = session["id"]
        for process in psutil.process_iter(["pid", "exe", "username", "create_time"], ad_value=None):
            info = process.info
            if not info.get("exe") or normalized(info["exe"]) != normalized(executable):
                continue
            if not info.get("username") or info["username"].casefold() != user or process.pid <= 4 or process.pid == os.getpid():
                skipped += 1
                continue
            try:
                created = process.create_time()
                if created != info["create_time"] or normalized(process.exe()) != normalized(executable):
                    skipped += 1
                    continue
                if db.execute("SELECT 1 FROM priorities WHERE session_id=? AND pid=? AND created=?", (session_id, process.pid, created)).fetchone():
                    continue
                original = process.nice()
                if original != psutil.NORMAL_PRIORITY_CLASS:
                    skipped += 1
                    continue
                db.execute("INSERT INTO priorities VALUES(?,?,?,?,?,?,?,?)",
                           (session_id, process.pid, created, psutil.boot_time(), executable, int(original), int(target), "Pending"))
                db.commit()
                process.nice(target)
                if process.nice() != target:
                    raise RuntimeError("Priority could not be verified.")
                db.execute("UPDATE priorities SET state='Applied' WHERE session_id=? AND pid=? AND created=?", (session_id, process.pid, created))
                db.commit()
                changed += 1
            except (psutil.Error, OSError):
                skipped += 1
        return f"Priority changed: {changed}. Skipped: {skipped}. Original priority will be checked on End Session."


def restore_priorities(db, session_id):
    rows = db.execute("SELECT * FROM priorities WHERE session_id=? AND state IN ('Applied','Pending')", (session_id,)).fetchall()
    for row in rows:
        state = "Gone"
        try:
            if row["boot"] == psutil.boot_time():
                p = psutil.Process(row["pid"])
                if p.create_time() == row["created"] and normalized(p.exe()) == normalized(row["executable"]):
                    current = p.nice()
                    if current == row["applied"]:
                        p.nice(row["original"])
                        if p.nice() != row["original"]:
                            raise RuntimeError("Priority restore could not be confirmed. Try End Session again.")
                        state = "Restored"
                    else:
                        state = "External priority kept"
        except psutil.NoSuchProcess:
            pass
        db.execute("UPDATE priorities SET state=? WHERE session_id=? AND pid=? AND created=?", (state, session_id, row["pid"], row["created"]))
