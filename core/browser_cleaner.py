import os
import stat
import subprocess
from pathlib import Path


def is_safe_directory(path):

    try:

        for part in [path, *path.parents]:

            info = part.lstat()

            if not stat.S_ISDIR(info.st_mode):
                return False

            if (
                info.st_file_attributes
                & stat.FILE_ATTRIBUTE_REPARSE_POINT
            ):
                return False

        return True

    except OSError:

        return False


def get_browser_cache_locations():

    local_app_data = os.environ.get("LOCALAPPDATA")

    if not local_app_data:
        return {}

    base = Path(local_app_data)

    locations = {}

    chromium_browsers = {

        "Google Chrome": (
            base / "Google" / "Chrome" / "User Data"
        ),

        "Microsoft Edge": (
            base / "Microsoft" / "Edge" / "User Data"
        ),

        "Brave": (
            base / "BraveSoftware"
            / "Brave-Browser" / "User Data"
        )
    }

    # Chromium-based browsers

    for browser, root in chromium_browsers.items():

        if not is_safe_directory(root):
            continue

        try:
            profiles = list(root.iterdir())

        except OSError:
            continue

        for profile in profiles:

            if not (
                profile.name == "Default"
                or profile.name.startswith("Profile ")
            ):
                continue

            cache = profile / "Cache" / "Cache_Data"

            if is_safe_directory(cache):

                locations.setdefault(
                    browser, []
                ).append(cache)

    # Mozilla Firefox

    firefox = (
        base / "Mozilla" / "Firefox" / "Profiles"
    )

    if is_safe_directory(firefox):

        try:
            profiles = list(firefox.iterdir())

        except OSError:
            profiles = []

        for profile in profiles:

            cache = profile / "cache2" / "entries"

            if is_safe_directory(cache):

                locations.setdefault(
                    "Mozilla Firefox", []
                ).append(cache)

    # Opera browsers

    opera_browsers = {

        "Opera": (
            base / "Opera Software" / "Opera Stable"
        ),

        "Opera GX": (
            base / "Opera Software" / "Opera GX Stable"
        )
    }

    for browser, root in opera_browsers.items():

        for profile in (root, root / "Default"):

            cache = profile / "Cache" / "Cache_Data"

            if is_safe_directory(cache):

                locations.setdefault(
                    browser, []
                ).append(cache)

    return locations


def scan_browser_caches():

    from core.cleaner import scan_directory

    locations = get_browser_cache_locations()

    results = {}

    for browser, paths in locations.items():

        browser_result = {
            "size": 0,
            "files": 0,
            "skipped": 0,
            "profiles": 0,
            "available": False,
            "file_list": [],
            "profile_details": []
        }

        for path in paths:

            if not is_safe_directory(path):
                browser_result["skipped"] += 1
                continue

            data = scan_directory(path)

            browser_result["size"] += data["size"]
            browser_result["files"] += data["files"]
            browser_result["skipped"] += data["skipped"]

            if data["available"]:

                browser_result["available"] = True
                browser_result["profiles"] += 1

            profile = path.parent.parent.name

            for file in data.get("file_list", []):

                browser_result["file_list"].append({
                    **file,
                    "browser": browser,
                    "profile": profile,
                    "cache_root": str(path)
                })

            browser_result["profile_details"].append({
                "profile": profile,
                "path": str(path),
                "size": data["size"],
                "files": data["files"],
                "available": data["available"]
            })

        results[browser] = browser_result

    return results


def scan_browser_cache():

    browsers = scan_browser_caches()

    result = {
        "size": 0,
        "files": 0,
        "skipped": 0,
        "available": False,
        "file_list": [],
        "browsers": browsers
    }

    for data in browsers.values():

        result["size"] += data["size"]
        result["files"] += data["files"]
        result["skipped"] += data["skipped"]

        result["file_list"].extend(
            data["file_list"]
        )

        if data["available"]:
            result["available"] = True

    return result

BROWSER_SETTINGS = {

    "Google Chrome": (
        "Google/Chrome/Application/chrome.exe",
        "chrome://settings/clearBrowserData"
    ),

    "Microsoft Edge": (
        "Microsoft/Edge/Application/msedge.exe",
        "edge://settings/clearBrowserData"
    ),

    "Mozilla Firefox": (
        "Mozilla Firefox/firefox.exe",
        "about:preferences#privacy"
    ),

    "Brave": (
        "BraveSoftware/Brave-Browser/Application/brave.exe",
        "brave://settings/clearBrowserData"
    ),

    "Opera": (
        "Programs/Opera/launcher.exe",
        "opera://settings/clearBrowserData"
    ),

    "Opera GX": (
        "Programs/Opera GX/launcher.exe",
        "opera://settings/clearBrowserData"
    )
}


def find_browser_executable(browser):

    if browser not in BROWSER_SETTINGS:

        raise ValueError("Unsupported browser")

    relative, _ = BROWSER_SETTINGS[browser]

    for key in (
        "LOCALAPPDATA",
        "ProgramFiles",
        "ProgramFiles(x86)"
    ):

        base = os.environ.get(key)

        if not base:
            continue

        path = Path(base) / relative

        if path.is_file():
            return path

    raise FileNotFoundError(
        f"{browser} executable not found."
    )


def open_browser_cache_settings(browser):

    path = find_browser_executable(browser)

    _, settings = BROWSER_SETTINGS[browser]

    subprocess.Popen([
        str(path),
        settings
    ])
