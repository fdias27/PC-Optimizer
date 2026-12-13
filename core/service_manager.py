import os
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

import psutil
import pywintypes
import win32api
import win32event
import win32process
import win32service as scm
from win32com.shell import shell, shellcon

OPTIONAL_SERVICES = {
    "xboxgipsvc": ("XboxGipSvc", "Xbox accessories may stop working."),
    "mapsbroker": ("MapsBroker", "Downloaded maps may become unavailable."),
    "xblgamesave": ("XblGameSave", "Xbox game save synchronization may stop."),
    "spooler": ("Spooler", "Printing and pending print jobs may be affected."),
}


def service_warning(name):
    return OPTIONAL_SERVICES.get(name.casefold(), ("", "Service changes are not supported."))[1]


def allowed_action(name, action):
    return name.casefold() in OPTIONAL_SERVICES and action in ("start", "stop")


def service_command(name, action):
    if name.casefold() not in OPTIONAL_SERVICES:
        raise PermissionError("Unsupported service.")
    canonical = OPTIONAL_SERVICES[name.casefold()][0]
    if action in ("start", "stop"):
        return f"{action} {canonical}"
    if action in ("manual", "disabled"):
        return f"config {canonical} start= " + ("demand" if action == "manual" else "disabled")
    raise PermissionError("Unsupported action.")


def control_service(name, action):
    if not allowed_action(name, action):
        raise PermissionError("This service or action is protected.")
    details = get_service_details(name)
    expected = "stopped" if action == "start" else "running"
    target = "running" if action == "start" else "stopped"
    if details["Status"] != expected:
        raise ValueError("Service status changed. Refresh details.")
    if details["Dependencies"] != "None" or details["Active dependent services"] != "None":
        raise ValueError("Dependencies detected or unavailable.")
    if action == "start" and details["Startup type"] not in ("manual", "automatic"):
        raise ValueError("Service startup is disabled or unknown.")

    def apply():
        run_elevated_sc(service_command(name, action))
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if psutil.win_service_get(name).status() == target:
                return
            time.sleep(0.3)
        raise RuntimeError("Final service status could not be confirmed.")
    return record_change(name, expected, target, apply)


def run_elevated_sc(arguments):
    if arguments not in {service_command(name, action) for name in OPTIONAL_SERVICES for action in ("start", "stop", "manual", "disabled")}:
        raise PermissionError("Unsupported service command.")
    executable = str(Path(os.environ["SystemRoot"]) / "System32" / "sc.exe")
    result = shell.ShellExecuteEx(
        fMask=shellcon.SEE_MASK_NOCLOSEPROCESS,
        lpVerb="runas", lpFile=executable,
        lpParameters=arguments, nShow=0
    )
    handle = result["hProcess"]
    try:
        if win32event.WaitForSingleObject(handle, 30000) != win32event.WAIT_OBJECT_0:
            raise RuntimeError("Command still pending. Check service status before retrying.")
        code = win32process.GetExitCodeProcess(handle)
        if code != 0:
            raise RuntimeError(f"Windows rejected the command ({code}).")
    finally:
        win32api.CloseHandle(handle)


def startup_history_db():
    folder = Path(os.environ["LOCALAPPDATA"]) / "PCOptimizer"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(folder / "service_history.db")
    db.execute("""CREATE TABLE IF NOT EXISTS startup_changes (
        id INTEGER PRIMARY KEY, stamp TEXT, name TEXT,
        previous TEXT, target TEXT, outcome TEXT, action TEXT)""")
    try:
        db.execute("BEGIN IMMEDIATE")
        columns = {row[1] for row in db.execute("PRAGMA table_info(startup_changes)")}
        if "action" not in columns:
            db.execute("ALTER TABLE startup_changes ADD COLUMN action TEXT")
        db.commit()
    except Exception:
        db.close()
        raise
    return db


def service_history():
    with closing(startup_history_db()) as db:
        db.row_factory = sqlite3.Row
        rows = [dict(row) for row in db.execute("SELECT * FROM startup_changes ORDER BY id DESC LIMIT 100")]
        for row in rows:
            if not row["action"]:
                row["action"] = {"running": "Start", "stopped": "Stop"}.get(row["target"], "Startup change")
        return rows


def change_startup(name, previous, target, restore_id=None):
    if not allowed_action(name, "start") or {previous, target} != {"manual", "disabled"}:
        raise PermissionError("Unsupported startup change.")
    details = get_service_details(name)
    if (details["Status"] != "stopped" or details["Startup type"] != previous
            or details["Dependencies"] != "None" or details["Active dependent services"] != "None"):
        raise ValueError("Service must be stopped with no detected dependencies. Refresh details.")

    def apply():
        run_elevated_sc(service_command(name, target))
        if psutil.win_service_get(name).start_type() != target:
            raise RuntimeError("Startup change could not be confirmed.")
    return record_change(name, previous, target, apply, restore_id)


def record_change(name, previous, target, apply, restore_id=None):
    with closing(startup_history_db()) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN IMMEDIATE")
        if restore_id is not None:
            last = db.execute("""SELECT * FROM startup_changes
                WHERE lower(name)=? AND target IN ('manual','disabled')
                ORDER BY id DESC LIMIT 1""", (name.lower(),)).fetchone()
            if not last or last["id"] != restore_id or last["outcome"] != "Verified" or last["target"] != previous or last["previous"] != target:
                raise ValueError("History changed or is unconfirmed. Restore blocked.")
        action = "Restore" if restore_id is not None else {"running": "Start", "stopped": "Stop"}.get(target, "Startup change")
        cursor = db.execute("INSERT INTO startup_changes(stamp,name,previous,target,outcome,action) VALUES (?,?,?,?,?,?)",
                            (datetime.now(timezone.utc).isoformat(), name, previous, target, "Pending", action))
        record = cursor.lastrowid
        db.commit()
        try:
            apply()
        except Exception:
            db.execute("UPDATE startup_changes SET outcome='Unconfirmed' WHERE id=?", (record,))
            db.commit()
            raise
        try:
            db.execute("UPDATE startup_changes SET outcome='Verified' WHERE id=?", (record,))
            db.commit()
        except sqlite3.Error as error:
            raise RuntimeError(f"Service changed to {target}, but history confirmation failed: {error}") from error
    return target


@contextmanager
def service_handle(name, access):
    manager = scm.OpenSCManager(None, None, scm.SC_MANAGER_CONNECT)
    try:
        handle = scm.OpenService(manager, name, access)
        try:
            yield handle
        finally:
            scm.CloseServiceHandle(handle)
    finally:
        scm.CloseServiceHandle(manager)


def inspect_service_access(name):
    result = {}
    for label, access in (
        ("Permission to start", scm.SERVICE_START),
        ("Permission to stop", scm.SERVICE_STOP),
        ("Permission to change startup", scm.SERVICE_CHANGE_CONFIG),
    ):
        try:
            with service_handle(name, access):
                result[label] = "Granted"
        except pywintypes.error as error:
            result[label] = "Denied" if error.winerror == 5 else "Unavailable"

    try:
        with service_handle(name, scm.SERVICE_QUERY_CONFIG) as handle:
            config = scm.QueryServiceConfig(handle)
            result["Dependencies"] = ", ".join(config[6] or []) or "None"
    except pywintypes.error:
        result["Dependencies"] = "Unavailable"

    try:
        with service_handle(name, scm.SERVICE_ENUMERATE_DEPENDENTS) as handle:
            dependents = scm.EnumDependentServices(handle, scm.SERVICE_ACTIVE)
            result["Active dependent services"] = ", ".join(row[0] for row in dependents) or "None"
    except pywintypes.error:
        result["Active dependent services"] = "Unavailable"
    return result


def protection_reason(name):
    critical = {
        "rpcss", "dcomlaunch", "rpceptmapper", "eventlog",
        "windefend", "mpssvc", "bfe", "wuauserv", "cryptsvc",
        "lsm", "samss", "plugplay", "power", "dhcp", "dnscache",
        "securityhealthservice", "wscsvc", "winmgmt"
    }
    if name.casefold() in critical:
        return "Protected Windows service"
    if allowed_action(name, "start"):
        return "Optional service - manual control supported"
    return "Read-only - changes are not supported"


def get_service_details(name):
    service = psutil.win_service_get(name)
    fields = {
        "Internal name": service.name,
        "Display name": service.display_name,
        "Status": service.status,
        "Startup type": service.start_type,
        "Process ID": service.pid,
        "Account": service.username,
        "Executable command": service.binpath,
        "Description": service.description,
    }
    details = {}
    for label, read in fields.items():
        try:
            value = read()
            details[label] = str(value) if value is not None and value != "" else "Unavailable"
        except (psutil.Error, OSError):
            details[label] = "Unavailable"
    details["Protection"] = protection_reason(name)
    details.update(inspect_service_access(name))
    return details


def get_services():
    rows = []
    skipped = 0
    for service in psutil.win_service_iter():
        try:
            data = service.as_dict()
        except (psutil.Error, OSError):
            skipped += 1
            continue
        rows.append({
            "name": data["name"],
            "display": data.get("display_name") or data["name"],
            "status": data.get("status") or "unknown",
            "start": data.get("start_type") or "unknown",
            "pid": data.get("pid"),
        })
    return sorted(rows, key=lambda row: row["display"].casefold()), skipped
