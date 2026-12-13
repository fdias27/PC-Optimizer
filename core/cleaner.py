import ctypes
import os
import stat
import time
from ctypes import wintypes
from pathlib import Path

kernel32 = ctypes.WinDLL(
    "kernel32",
    use_last_error=True
)


kernel32.CreateFileW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.HANDLE
]

kernel32.CreateFileW.restype = wintypes.HANDLE

kernel32.CloseHandle.argtypes = [
    wintypes.HANDLE
]

kernel32.CloseHandle.restype = wintypes.BOOL


GENERIC_READ = 0x80000000
DELETE = 0x00010000
OPEN_EXISTING = 3
FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000

INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

ERROR_SHARING_VIOLATION = 32
ERROR_LOCK_VIOLATION = 33

CLEANUP_RULES = {

    "Temporary Files": {
        "extensions": {".tmp", ".temp"},
        "minimum_age": 24 * 60 * 60
    },

    "Windows Temp": {
        "extensions": {".tmp", ".temp"},
        "minimum_age": 24 * 60 * 60
    },

    "Application Crash Dumps": {
        "extensions": {".dmp"},
        "minimum_age": 7 * 24 * 60 * 60
    },

    "Thumbnail Cache": {
        "extensions": {".db"},
        "minimum_age": 24 * 60 * 60
    },

    "Windows Error Reports": {
        "extensions": {
            ".wer",
            ".dmp",
            ".mdmp",
            ".hdmp"
        },
        "minimum_age": 7 * 24 * 60 * 60
    }
}


def get_cleanup_locations():

    locations = {}

    local_app_data = os.environ.get("LOCALAPPDATA")
    windows = os.environ.get("SystemRoot")

    if local_app_data:

        locations["Temporary Files"] = (
            Path(local_app_data) / "Temp"
        )

        locations["Application Crash Dumps"] = (
            Path(local_app_data) / "CrashDumps"
        )

        locations["Thumbnail Cache"] = (
            Path(local_app_data)
            / "Microsoft"
            / "Windows"
            / "Explorer"
        )

        locations["DirectX Shader Cache"] = (
            Path(local_app_data) / "D3DSCache"
        )

        locations["Windows Error Reports"] = (
            Path(local_app_data)
            / "Microsoft"
            / "Windows"
            / "WER"
            / "ReportArchive"
        )

    if windows:
        locations["Windows Temp"] = (
            Path(windows) / "Temp"
        )

    return locations


def scan_directory(directory):

    total_size = 0
    file_count = 0
    skipped = 0
    file_list = []

    def unavailable(reason, error=None):
        return dict(size=0, files=0, skipped=int(reason != "missing"),
                    available=False, file_list=[], reason=reason,
                    error=str(error or ""))

    def failure(error):
        if isinstance(error, FileNotFoundError):
            return unavailable("missing", error)
        if isinstance(error, PermissionError):
            return unavailable("denied", error)
        return unavailable("failed", error)

    directory = Path(directory)
    try:
        info = directory.lstat()
        if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            return unavailable("link")
        if not stat.S_ISDIR(info.st_mode):
            return unavailable("invalid")
    except OSError as error:
        return failure(error)

    visited_root = False
    first_error = None

    def handle_error(error):
        nonlocal skipped, first_error
        skipped += 1
        if first_error is None:
            first_error = error

    for root, folders, files in os.walk(
        directory,
        followlinks=False,
        onerror=handle_error
    ):

        visited_root = True
        # Skip symbolic links and junctions
        for folder in folders[:]:

            folder_path = Path(root) / folder

            try:
                attributes = folder_path.lstat().st_file_attributes

                if attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    folders.remove(folder)
                    skipped += 1

            except OSError:
                folders.remove(folder)
                skipped += 1

        for file in files:

            file_path = Path(root) / file

            try:
                info = file_path.lstat()

                if (
                    info.st_file_attributes
                    & stat.FILE_ATTRIBUTE_REPARSE_POINT
                ):
                    skipped += 1
                    continue

                if not stat.S_ISREG(info.st_mode):
                    skipped += 1
                    continue

                total_size += info.st_size
                file_count += 1
                file_list.append({
                    "name": file_path.name,
                    "path": str(file_path),
                    "size": info.st_size,
                    "modified": info.st_mtime_ns,
                    "device": info.st_dev,
                    "inode": info.st_ino
                })

            except OSError:
                skipped += 1

    if not visited_root:
        return failure(first_error)

    return {
        "error": str(first_error or ""),
        "size": total_size,
        "files": file_count,
        "skipped": skipped,
        "available": True,
        "file_list": file_list
    }


def scan_system():

    results = {}

    locations = get_cleanup_locations()

    for name, path in locations.items():

        data = scan_directory(path)

        if name == "Thumbnail Cache":

            files = [
                file
                for file in data.get("file_list", [])
                if Path(file["path"]).parent == path
                and file["name"].lower().startswith("thumbcache_")
                and file["name"].lower().endswith(".db")
                and file["name"].lower() != "thumbcache_idx.db"
            ]

            data["file_list"] = files
            data["files"] = len(files)

            data["size"] = sum(
                file["size"] for file in files
            )

        results[name] = data

    from core.browser_cleaner import scan_browser_cache

    results["Browser Cache"] = scan_browser_cache()

    from core.recycle_bin import scan_recycle_bin

    results["Recycle Bin"] = scan_recycle_bin()

    return results


def format_size(size):

    units = ["B", "KB", "MB", "GB", "TB"]

    for unit in units:

        if size < 1000 or unit == "TB":
            return f"{size:.2f} {unit}"

        size /= 1000


def check_file_access(path):

    handle = kernel32.CreateFileW(
        str(path),
        GENERIC_READ | DELETE,
        0,
        None,
        OPEN_EXISTING,
        FILE_FLAG_OPEN_REPARSE_POINT,
        None
    )

    if handle == INVALID_HANDLE_VALUE:

        error = ctypes.get_last_error()

        if error in (
            ERROR_SHARING_VIOLATION,
            ERROR_LOCK_VIOLATION
        ):
            return False, "File in use"

        return False, "Access restricted"

    kernel32.CloseHandle(handle)

    return True, "Accessible"


PROTECTED_ATTRIBUTES = (
    stat.FILE_ATTRIBUTE_SYSTEM | stat.FILE_ATTRIBUTE_READONLY | stat.FILE_ATTRIBUTE_OFFLINE
)


def validate_cleanup_file(category, file):

    locations = get_cleanup_locations()
    root = locations.get(category)

    if root is None:
        return False, "Unknown cleanup category"

    try:
        root = Path(os.path.abspath(root))
        path = Path(os.path.abspath(file["path"]))

        if not path.is_relative_to(root) or path == root:
            return False, "Outside allowed directory"

        # Reject links and junctions in the entire path
        for part in [path, *path.parents]:

            info = part.lstat()

            if info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                return False, "Reparse point detected"

        info = path.lstat()

        if info.st_file_attributes & PROTECTED_ATTRIBUTES:
            return False, "Protected or offline file"

        if not stat.S_ISREG(info.st_mode):
            return False, "Not a regular file"

        if info.st_nlink != 1:
            return False, "Multiple hard links"

        if (
            info.st_size != file["size"]
            or info.st_mtime_ns != file["modified"]
            or info.st_dev != file.get("device")
            or info.st_ino != file.get("inode")
        ):
            return False, "File changed since scan"

        if category == "Thumbnail Cache":

            if (
                path.parent != root
                or not path.name.lower().startswith("thumbcache_")
                or path.name.lower() == "thumbcache_idx.db"
            ):

                return False, "File type excluded"

        rules = CLEANUP_RULES.get(category)

        if rules is None:
            return False, "Unknown cleanup rules"

        if path.suffix.lower() not in rules["extensions"]:

            return False, "File type excluded"

        minimum_age = rules["minimum_age"]

        age = time.time() - info.st_mtime

        if age < minimum_age:
            return False, "Recently modified"

        accessible, reason = check_file_access(path)

        if not accessible:
            return False, reason

        return True, "Eligible"

    except (OSError, ValueError):
        return False, "File unavailable"


MANAGED_CLEANUP_CATEGORIES = frozenset({
    "Browser Cache", "DirectX Shader Cache", "Recycle Bin",
})


def iter_selected_files(data):
    paths = data.get("selected_paths")
    for file in data.get("file_list", []):
        if paths is None or file["path"] in paths:
            yield file


def summarize_selection(results, selected_categories):
    """Return per-category (file count, bytes), then checked count and bytes."""
    categories = {}
    count = size = 0
    for name, data in results.items():
        if name in MANAGED_CLEANUP_CATEGORIES or not data.get("available"):
            continue
        category_count = category_size = 0
        for file in iter_selected_files(data):
            category_count += 1
            category_size += file["size"]
        categories[name] = (category_count, category_size)
        if name in selected_categories:
            count += category_count
            size += category_size
    return categories, count, size


def prepare_cleanup(results, selected_categories):

    plan = {
        "eligible": [],
        "skipped": [],
        "total_size": 0
    }

    for category in selected_categories:

        data = results.get(category, {})

        if not data.get("available"):
            continue

        for file in iter_selected_files(data):

            valid, reason = validate_cleanup_file(
                category,
                file
            )

            entry = {
                **file,
                "category": category
            }

            if valid:

                plan["eligible"].append(entry)
                plan["total_size"] += file["size"]

            else:

                entry["reason"] = reason
                plan["skipped"].append(entry)

    return plan
