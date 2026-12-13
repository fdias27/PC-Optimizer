import os

import psutil


def normalize(path):
    return os.path.normcase(os.path.normpath(path))


def match_activity(games, processes):
    result = {}
    for game in games:
        if game.get("auxiliary") or game.get("missing"):
            continue
        exact = game.get("executable")
        folder = normalize(game["path"])
        matches = []
        for process in processes:
            exe = process.get("exe")
            if not exe:
                continue
            exe = normalize(exe)
            if exact:
                matched = exe == normalize(exact)
            else:
                # Folder matches are indicative; they can include game helpers.
                matched = exe.startswith(folder.rstrip("\\/") + os.sep)
                if any(word in os.path.basename(exe).lower() for word in ("unins", "crash", "installer", "setup", "easyanticheat", "launcher", "reporter")):
                    matched = False
            if matched:
                matches.append(process["pid"])
        if matches:
            result[game["id"]] = {"pids": sorted(set(matches)), "exact": bool(exact)}
    return result


def read_activity(games):
    rows = []
    inaccessible = 0
    for process in psutil.process_iter(["pid", "exe"], ad_value=None):
        try:
            data = process.info
            if not data["exe"]:
                inaccessible += 1
            else:
                rows.append(data)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            inaccessible += 1
    return match_activity(games, rows), inaccessible


def watch_game(executable, identities):
    """Observe the exact executable; retain inaccessible previously seen processes."""
    boot = psutil.boot_time()
    live = []
    uncertain = []
    for pid, created, measured_boot in identities:
        if measured_boot != boot:
            continue
        try:
            p = psutil.Process(pid)
            if p.create_time() != created:
                continue
            if normalize(p.exe()) == normalize(executable):
                live.append([pid, created, boot])
        except psutil.NoSuchProcess:
            pass
        except (psutil.AccessDenied, OSError):
            uncertain.append([pid, created, boot])
    for p in psutil.process_iter(["pid", "exe", "create_time"], ad_value=None):
        try:
            info = p.info
            if info.get("exe") and info.get("create_time") is not None and normalize(info["exe"]) == normalize(executable):
                identity = [info["pid"], info["create_time"], boot]
                if identity not in live:
                    live.append(identity)
        except (psutil.Error, OSError):
            continue
    return live, uncertain
