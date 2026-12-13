import os
import sqlite3
from contextlib import closing
from pathlib import Path

GOALS = ("Keep current plan", "Balanced", "High Performance", "Power Saver")


def database():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PCOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "game_profiles.db")
    db.execute("""CREATE TABLE IF NOT EXISTS profiles(
        id TEXT PRIMARY KEY, goal TEXT NOT NULL, executable TEXT NOT NULL)""")
    return db


def list_profiles():
    with closing(database()) as db:
        return {key: dict(goal=goal, executable=exe)
                for key, goal, exe in db.execute("SELECT id,goal,executable FROM profiles")}


def save_profile(game, goal, executable):
    if game.get("auxiliary") or goal not in GOALS:
        raise ValueError("Invalid game or power preference.")
    if executable:
        path = Path(executable)
        if not path.is_absolute() or path.suffix.lower() != ".exe" or not path.is_file():
            raise ValueError("Choose an existing executable.")
        path = path.resolve(strict=True)
        if not path.is_relative_to(Path(game["path"]).resolve()):
            raise ValueError("The executable must be inside the game installation folder.")
        executable = str(path)
    with closing(database()) as db, db:
        db.execute("INSERT OR REPLACE INTO profiles VALUES(?,?,?)", (game["id"], goal, executable))
