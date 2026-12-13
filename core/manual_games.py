import os
import sqlite3
import uuid
from contextlib import closing
from pathlib import Path


def database():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PCOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "manual_games.db")
    db.execute("""CREATE TABLE IF NOT EXISTS games(
        id TEXT PRIMARY KEY, name TEXT NOT NULL,
        executable TEXT NOT NULL, path_key TEXT UNIQUE NOT NULL)""")
    return db


def add_game(name, executable):
    name = name.strip()
    path = Path(executable)
    if not name or len(name) > 150:
        raise ValueError("Enter a game name (1-150 characters).")
    if not path.is_absolute() or path.suffix.lower() != ".exe" or not path.is_file():
        raise ValueError("Select an existing executable (.exe).")
    path = path.resolve(strict=True)
    with closing(database()) as db, db:
        try:
            db.execute("INSERT INTO games VALUES(?,?,?,?)",
                       ("manual:" + uuid.uuid4().hex, name, str(path), os.path.normcase(str(path))))
        except sqlite3.IntegrityError as error:
            raise ValueError("This executable is already in your manual library.") from error


def list_games():
    with closing(database()) as db:
        rows = db.execute("SELECT id,name,executable FROM games ORDER BY name COLLATE NOCASE").fetchall()
    return [dict(id=key, name=name, launcher="Manual", path=str(Path(exe).parent),
                 executable=exe, icon_path=exe if Path(exe).is_file() else None,
                 missing=not Path(exe).is_file()) for key, name, exe in rows]


def remove_game(key):
    with closing(database()) as db, db:
        if db.execute("DELETE FROM games WHERE id=?", (key,)).rowcount != 1:
            raise ValueError("Manual entry not found.")
