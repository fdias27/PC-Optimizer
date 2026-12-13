import ctypes
from ctypes import wintypes

import psutil


class RecycleBinInfo(ctypes.Structure):

    _fields_ = [
        ("cbSize", wintypes.DWORD),
        ("i64Size", ctypes.c_longlong),
        ("i64NumItems", ctypes.c_longlong)
    ]


shell32 = ctypes.WinDLL("shell32.dll")

shell32.SHQueryRecycleBinW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(RecycleBinInfo)
]

shell32.SHQueryRecycleBinW.restype = ctypes.c_long


def query_recycle_bin(root=None):

    info = RecycleBinInfo()

    info.cbSize = ctypes.sizeof(info)

    status = shell32.SHQueryRecycleBinW(
        root,
        ctypes.byref(info)
    )

    if status != 0:

        return {
            "available": False,
            "size": 0,
            "files": 0,
            "error": (
                f"0x{status & 0xFFFFFFFF:08X}"
            )
        }

    return {
        "available": True,
        "size": info.i64Size,
        "files": info.i64NumItems
    }


def get_recycle_bin_details():

    drives = {}

    for disk in psutil.disk_partitions():

        options = disk.opts.split(",")

        if not (
            "fixed" in options
            or "removable" in options
        ):
            continue

        root = disk.mountpoint

        drives[root] = query_recycle_bin(root)

    total = query_recycle_bin()

    return {
        "total": total,
        "drives": drives
    }


def scan_recycle_bin():

    details = get_recycle_bin_details()
    total = details["total"]

    return {
        "available": total["available"],
        "size": total["size"],
        "files": total["files"],
        "skipped": 0,
        "file_list": [],
        "drives": details["drives"]
    }

shell32.SHEmptyRecycleBinW.argtypes = [
    wintypes.HWND,
    wintypes.LPCWSTR,
    wintypes.DWORD
]

shell32.SHEmptyRecycleBinW.restype = ctypes.c_long


def empty_recycle_bin(hwnd):

    status = shell32.SHEmptyRecycleBinW(
        hwnd,
        None,
        0
    )

    return status & 0xFFFFFFFF
