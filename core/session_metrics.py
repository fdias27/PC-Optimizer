import math
from contextlib import closing

import psutil

from core.error_log import log_error
from core.gaming_session import database
from core.gpu_manager import get_universal_gpu_metrics


def valid(value):
    return isinstance(value, (float, int)) and math.isfinite(value) and 0 <= value <= 100


def sample():
    result = {"CPU": psutil.cpu_percent(interval=0.3),
              "RAM": psutil.virtual_memory().percent}
    try:
        graphics = get_universal_gpu_metrics()
        usage = [g.get("usage") for g in graphics if valid(g.get("usage"))]
        if usage:
            result["GPU"] = max(usage)
    except Exception:
        log_error()
    return result


def init(db):
    db.execute("""CREATE TABLE IF NOT EXISTS session_metrics(
        session_id INTEGER NOT NULL, metric TEXT NOT NULL,
        samples INTEGER NOT NULL, total REAL NOT NULL, peak REAL NOT NULL,
        PRIMARY KEY(session_id, metric))""")


def record(session_id, values):
    with closing(database()) as db, db:
        init(db)
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM sessions WHERE id=? AND ended IS NULL AND outcome='Active'", (session_id,)).fetchone():
            return False
        for metric in ("CPU", "RAM", "GPU"):
            value = values.get(metric)
            if not valid(value):
                continue
            db.execute("""INSERT INTO session_metrics VALUES(?,?,1,?,?)
                ON CONFLICT(session_id,metric) DO UPDATE SET
                samples=samples+1,total=total+excluded.total,peak=max(peak,excluded.peak)""",
                (session_id, metric, value, value))
        return True


def read_metrics(session_id):
    with closing(database()) as db:
        init(db)
        rows = db.execute("SELECT metric,samples,total,peak FROM session_metrics WHERE session_id=?", (session_id,)).fetchall()
        return {r["metric"]: {"samples": r["samples"], "average": r["total"] / r["samples"], "peak": r["peak"]}
                for r in rows if r["samples"] > 0}
