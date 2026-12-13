import os

import psutil

from core.app_info import get_application_family, get_display_name


def get_processes():

    processes = []

    cpu_count = psutil.cpu_count() or 1

    for process in psutil.process_iter():

        if process.pid == 0:
            continue

        try:
            name = process.name()

            try:
                exe_path = process.exe()
            except (psutil.AccessDenied, psutil.ZombieProcess):
                exe_path = None

            cpu_usage = process.cpu_percent(interval=None) / cpu_count

            memory_usage = process.memory_info().rss / (1024 ** 2)

            display_name = get_display_name(name, exe_path)

            processes.append({
                "pid": process.pid,
                "name": name,
                "display_name": display_name,
                "path": exe_path,
                "created_at": process.create_time(),
                "cpu": round(cpu_usage, 1),
                "memory": round(memory_usage, 1),
            })

        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue

    return sorted(
        processes,
        key=lambda process: process["memory"],
        reverse=True
    )


def group_processes(processes):

    groups = {}

    for process in processes:

        path = process.get("path")

        family = get_application_family(
            process["name"],
            path
        )

        if family:
            key = f"family:{family.lower()}"

        else:
            key = (
                path.lower()
                if path
                else process["name"].lower()
            )

        if key not in groups:

            groups[key] = {
                "key": key,
                "name": family or process.get(
                    "display_name", process["name"]
                ),
                "path": path,
                "cpu": 0.0,
                "memory": 0.0,
                "count": 0,
                "processes": []
            }

        group = groups[key]

        group["cpu"] += process["cpu"]
        group["memory"] += process["memory"]
        group["count"] += 1

        group["processes"].append(process)

    for group in groups.values():

        group["cpu"] = round(group["cpu"], 1)
        group["memory"] = round(group["memory"], 1)

    return sorted(
        groups.values(),
        key=lambda group: group["memory"],
        reverse=True
    )

# Applications supported for manual termination
ALLOWED_APPS = {
    "notepad.exe",
    "calc.exe",
    "calculatorapp.exe",
    "firefox.exe",
    "chrome.exe",
    "code.exe",
    "discord.exe",
    "spotify.exe",
    "steam.exe",
    "teamspeak3.exe",
    "ts3client_win64.exe"
}


def validate_process(snapshot):

    pid = snapshot["pid"]

    if pid <= 4 or pid == os.getpid():
        raise PermissionError("This process is protected.")

    process = psutil.Process(pid)

    if process.create_time() != snapshot["created_at"]:
        raise PermissionError("Process identity has changed.")

    name = process.name().lower()
    path = process.exe()

    if not path or os.path.basename(path).lower() != name:
        raise PermissionError("Executable name does not match the process.")

    if name not in ALLOWED_APPS:
        raise PermissionError(
            "Termination is not supported for this process."
        )

    if process.username().casefold() != (
        psutil.Process().username().casefold()
    ):
        raise PermissionError(
            "This process belongs to another user."
        )

    expected_path = snapshot.get("path")

    if not expected_path or (
        os.path.normcase(path) != os.path.normcase(expected_path)
    ):
        raise PermissionError("Unable to verify process identity.")

    return process


def end_process(snapshot):

    process = validate_process(snapshot)

    if not process.is_running():
        raise PermissionError("Process is no longer running.")
    process.terminate()
