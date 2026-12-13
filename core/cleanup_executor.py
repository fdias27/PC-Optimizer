import ctypes
import os
import stat
from ctypes import wintypes
from pathlib import Path

from core.cleaner import (
    DELETE,
    FILE_FLAG_OPEN_REPARSE_POINT,
    GENERIC_READ,
    INVALID_HANDLE_VALUE,
    kernel32,
    OPEN_EXISTING,
    PROTECTED_ATTRIBUTES,
    validate_cleanup_file,
)


class FileIdentity(ctypes.Structure):

    _fields_ = [
        ("volume", ctypes.c_ulonglong),
        ("file_id", ctypes.c_ubyte * 16)
    ]


class FileBasicInfo(ctypes.Structure):

    _fields_ = [
        ("creation_time", ctypes.c_longlong),
        ("access_time", ctypes.c_longlong),
        ("write_time", ctypes.c_longlong),
        ("change_time", ctypes.c_longlong),
        ("attributes", wintypes.DWORD)
    ]


class FileStandardInfo(ctypes.Structure):

    _fields_ = [
        ("allocation_size", ctypes.c_longlong),
        ("file_size", ctypes.c_longlong),
        ("links", wintypes.DWORD),
        ("delete_pending", ctypes.c_ubyte),
        ("directory", ctypes.c_ubyte)
    ]


FILE_BASIC_INFO = 0
FILE_STANDARD_INFO = 1
FILE_DISPOSITION_INFO = 4
FILE_ID_INFO = 18


kernel32.GetFileInformationByHandleEx.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD
]

kernel32.GetFileInformationByHandleEx.restype = (
    wintypes.BOOL
)


kernel32.SetFileInformationByHandle.argtypes = [
    wintypes.HANDLE,
    ctypes.c_int,
    ctypes.c_void_p,
    wintypes.DWORD
]

kernel32.SetFileInformationByHandle.restype = (
    wintypes.BOOL
)


kernel32.GetFinalPathNameByHandleW.argtypes = [
    wintypes.HANDLE,
    wintypes.LPWSTR,
    wintypes.DWORD,
    wintypes.DWORD
]

kernel32.GetFinalPathNameByHandleW.restype = (
    wintypes.DWORD
)


def read_file_info(handle, info_type, structure):

    info = structure()

    success = kernel32.GetFileInformationByHandleEx(
        handle,
        info_type,
        ctypes.byref(info),
        ctypes.sizeof(info)
    )

    if not success:
        raise ctypes.WinError(ctypes.get_last_error())

    return info


def get_final_path(handle):

    buffer = ctypes.create_unicode_buffer(32768)

    length = kernel32.GetFinalPathNameByHandleW(
        handle,
        buffer,
        len(buffer),
        0
    )

    if not length or length >= len(buffer):
        raise OSError("Unable to verify final path")

    path = buffer.value

    if path.startswith("\\\\?\\"):
        path = path[4:]

    return os.path.normcase(os.path.abspath(path))


def delete_cleanup_file(file):

    valid, reason = validate_cleanup_file(
        file["category"],
        file
    )

    if not valid:
        return False, reason

    path = Path(os.path.abspath(file["path"]))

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
        return False, "File locked or inaccessible"

    try:

        identity = read_file_info(
            handle,
            FILE_ID_INFO,
            FileIdentity
        )

        basic = read_file_info(
            handle,
            FILE_BASIC_INFO,
            FileBasicInfo
        )

        standard = read_file_info(
            handle,
            FILE_STANDARD_INFO,
            FileStandardInfo
        )

        inode = int.from_bytes(
            bytes(identity.file_id),
            "little"
        )

        modified_ns = (
            basic.write_time - 116444736000000000
        ) * 100

        if (
            identity.volume != file["device"]
            or inode != file["inode"]
            or standard.file_size != file["size"]
            or modified_ns != file["modified"]
        ):

            return False, "File identity changed"

        if basic.attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:

            return False, "Reparse point detected"

        if basic.attributes & PROTECTED_ATTRIBUTES:
            return False, "Protected or offline file"

        if standard.directory or standard.links != 1:

            return False, "Unsafe file attributes"

        if standard.delete_pending:

            return False, "File already pending deletion"

        if get_final_path(handle) != os.path.normcase(str(path)):

            return False, "File path changed"

        disposition = ctypes.c_ubyte(1)

        success = kernel32.SetFileInformationByHandle(
            handle,
            FILE_DISPOSITION_INFO,
            ctypes.byref(disposition),
            ctypes.sizeof(disposition)
        )

        if not success:

            return False, "Deletion denied by Windows"

    except (OSError, ValueError, KeyError) as error:

        return False, str(error)

    finally:

        closed = kernel32.CloseHandle(handle)

    if not closed:
        return False, "Unable to close file handle"

    return True, "Marked for deletion"


def execute_cleanup(plan, progress_callback=None):

    report = {
        "deleted": [],
        "skipped": list(plan["skipped"]),
        "released_size": 0
    }

    files = plan["eligible"]
    total = len(files)

    for index, file in enumerate(files, 1):

        success, reason = delete_cleanup_file(file)

        if success:

            report["deleted"].append(file)

            report["released_size"] += file["size"]

        else:

            report["skipped"].append({
                **file,
                "reason": reason
            })

        if progress_callback is not None:

            progress_callback(index, total)

    return report
