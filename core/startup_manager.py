import ctypes
import json
import os
import re
import subprocess
from core.windows_tools import POWERSHELL
import time
import winreg
from ctypes import wintypes
from pathlib import Path
from uuid import UUID

from core.app_info import get_app_description, get_display_name

STARTUP_APPROVED_PATH = (
    r"Software\Microsoft\Windows\CurrentVersion"
    r"\Explorer\StartupApproved"
)


STARTUP_PATHS = (
    r"Software\Microsoft\Windows\CurrentVersion\Run",
    r"Software\Microsoft\Windows\CurrentVersion\RunOnce",
)


def get_registry_startup():

    entries = []
    errors = []

    locations = (
        (
            winreg.HKEY_CURRENT_USER,
            "Current user",
            0,
            "User"
        ),
        (
            winreg.HKEY_LOCAL_MACHINE,
            "All users",
            winreg.KEY_WOW64_64KEY,
            "64-bit"
        ),
        (
            winreg.HKEY_LOCAL_MACHINE,
            "All users",
            winreg.KEY_WOW64_32KEY,
            "32-bit"
        ),
    )

    for hive, scope, view, architecture in locations:

        for path in STARTUP_PATHS:

            try:

                with winreg.OpenKey(
                    hive,
                    path,
                    0,
                    winreg.KEY_READ | view
                ) as key:

                    index = 0

                    while True:

                        try:

                            name, command, value_type = (
                                winreg.EnumValue(key, index)
                            )

                        except OSError as error:

                            if error.winerror == 259:
                                break

                            raise

                        index += 1

                        if value_type not in (
                            winreg.REG_SZ,
                            winreg.REG_EXPAND_SZ
                        ):
                            continue

                        entries.append({
                            "name": name or "(Default)",
                            "value_name": name,
                            "command": command,
                            "scope": scope,
                            "source": path.rsplit("\\", 1)[-1],
                            "architecture": architecture,
                            "registry_path": path,
                            "view": view,
                            "value_type": value_type,
                        })

            except FileNotFoundError:
                continue

            except OSError as error:

                errors.append({
                    "scope": scope,
                    "architecture": architecture,
                    "path": path,
                    "error": str(error),
                })

    return {
        "entries": sorted(
            entries,
            key=lambda entry: (
                entry["name"].casefold(),
                entry["scope"],
                entry["architecture"],
            ),
        ),
        "errors": errors,
    }


def get_known_folder(folder_id):

    shell32 = ctypes.WinDLL("shell32.dll")
    ole32 = ctypes.WinDLL("ole32.dll")

    ole32.CoInitializeEx.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD
    ]

    ole32.CoInitializeEx.restype = ctypes.c_long

    ole32.CoUninitialize.argtypes = []
    ole32.CoUninitialize.restype = None

    ole32.CoTaskMemFree.argtypes = [
        ctypes.c_void_p
    ]

    ole32.CoTaskMemFree.restype = None

    shell32.SHGetKnownFolderPath.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.HANDLE,
        ctypes.POINTER(ctypes.c_void_p)
    ]

    shell32.SHGetKnownFolderPath.restype = ctypes.c_long

    init = ole32.CoInitializeEx(None, 2)

    if (
        init < 0
        and (init & 0xFFFFFFFF) != 0x80010106
    ):
        raise OSError(
            f"COM error: 0x{init & 0xFFFFFFFF:08X}"
        )

    guid = (ctypes.c_ubyte * 16).from_buffer_copy(
        UUID(folder_id).bytes_le
    )

    result = ctypes.c_void_p()

    try:

        status = shell32.SHGetKnownFolderPath(
            ctypes.byref(guid),
            0,
            None,
            ctypes.byref(result)
        )

        if status != 0 or not result.value:

            raise OSError(
                f"Known folder error: "
                f"0x{status & 0xFFFFFFFF:08X}"
            )

        return Path(
            ctypes.wstring_at(result.value)
        )

    finally:

        if result.value:
            ole32.CoTaskMemFree(result)

        if init >= 0:
            ole32.CoUninitialize()


def get_startup_folder_entries():

    entries = []
    errors = []

    folders = (
        (
            "Current user",
            "B97D20BB-F46A-4C97-BA10-5E3608430854"
        ),
        (
            "All users",
            "82A5EA35-D9CD-47C5-9629-E15D2F714E6E"
        ),
    )

    for scope, folder_id in folders:

        try:

            folder = get_known_folder(folder_id)

            for item in folder.iterdir():

                if item.name.lower() == "desktop.ini":
                    continue

                if not item.is_file():
                    continue

                entries.append({
                    "name": item.stem,
                    "scope": scope,
                    "source": "Startup Folder",
                    "path": str(item),
                    "extension": item.suffix.lower(),
                    "command": None,
                })

        except OSError as error:

            errors.append({
                "scope": scope,
                "source": "Startup Folder",
                "error": str(error),
            })

    return {
        "entries": sorted(
            entries,
            key=lambda entry: entry["name"].casefold()
        ),
        "errors": errors,
    }


def get_startup_entries():

    registry = get_registry_startup()
    folders = get_startup_folder_entries()

    return {
        "entries": sorted(
            registry["entries"] + folders["entries"],
            key=lambda entry: entry["name"].casefold()
        ),

        "errors": (
            registry["errors"] + folders["errors"]
        ),
    }


def decode_startup_status(data, value_type):

    if (
        value_type != winreg.REG_BINARY
        or not isinstance(data, bytes)
        or len(data) != 12
    ):
        return "Unknown"

    state = int.from_bytes(
        data[:4],
        "little"
    )

    if state in (2, 6):
        return "Enabled"

    if state in (3, 7):
        return "Disabled"

    return "Unknown"


def get_startup_status(entry):

    source = entry["source"]

    if source == "RunOnce":
        return "One-time"

    if source == "Run" and not entry.get("command", "").strip():
        return "Invalid"

    if source == "Startup Folder":

        subkey = "StartupFolder"
        name = Path(entry["path"]).name

    elif source == "Run":

        subkey = (
            "Run32"
            if entry.get("view") == winreg.KEY_WOW64_32KEY
            else "Run"
        )

        name = entry["value_name"]

    else:
        return "Unknown"

    hive = (
        winreg.HKEY_CURRENT_USER
        if entry["scope"] == "Current user"
        else winreg.HKEY_LOCAL_MACHINE
    )

    path = STARTUP_APPROVED_PATH + "\\" + subkey

    try:

        with winreg.OpenKey(
            hive,
            path,
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY
        ) as key:

            data, value_type = winreg.QueryValueEx(
                key,
                name
            )

        return decode_startup_status(data, value_type)

    except FileNotFoundError:
        entry["approval_missing"] = True
        return "Enabled"

    except OSError:
        return "Unknown"


def get_startup_executable(command):

    if not isinstance(command, str):
        return None

    command = os.path.expandvars(
        command.strip()
    )

    if command.startswith('"'):

        end = command.find('"', 1)

        if end == -1:
            return None

        candidate = command[1:end]

    else:

        match = re.match(
            r'(.+?\.exe)(?=\s|$)',
            command,
            re.IGNORECASE
        )

        if not match:
            return None

        candidate = match.group(1)

    if not re.match(
        r'^[A-Za-z]:[\\/]',
        candidate
    ):
        return None

    if not candidate.lower().endswith(".exe"):
        return None

    try:

        if Path(candidate).is_file():
            return candidate

    except OSError:
        pass

    return None


def enrich_startup_entry(entry):

    executable = get_startup_executable(
        entry.get("command")
    )

    if (
        entry["source"] == "Startup Folder"
        and entry.get("extension") == ".exe"
    ):

        executable = get_startup_executable(
            '"' + entry["path"] + '"'
        )

    entry["executable"] = executable
    entry["display_name"] = entry["name"]
    entry["publisher"] = "Unknown"

    if executable:

        entry["display_name"] = get_display_name(
            Path(executable).name,
            executable
        )

        entry["publisher"] = (
            get_app_description(
                executable,
                ("CompanyName",)
            )
            or "Unknown"
        )

    return entry


def get_startup_protection(entry):

    if entry.get("approval_missing"):
        return "No explicit startup approval record"

    if entry["source"] == "RunOnce":
        return "One-time setup or update entry"

    if entry["status"] not in (
        "Enabled",
        "Disabled"
    ):
        return "Startup status cannot be safely changed"

    if entry["scope"] != "Current user":
        return "System-wide startup entry"

    if entry["source"] != "Run":
        return "Startup source not supported for changes"

    executable = entry.get("executable")

    if not executable:
        return "Executable could not be resolved"

    name = Path(executable).name.casefold()

    optional_apps = {
        "firefox.exe",
        "msedge.exe",
        "parsecd.exe"
    }

    if name not in optional_apps:
        return "Application not approved for startup changes"

    return None


def get_packaged_startup():
    """Read startup tasks declared by packages installed for the current user."""
    script = r"""
    [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
    $ErrorActionPreference = 'Stop'
    $entries = @()
    $errorsFound = @()
    $startNames = @{}
    foreach ($app in @(Get-StartApps -ErrorAction SilentlyContinue)) {
        if ($app.AppID) { $startNames[$app.AppID] = $app.Name }
    }
    foreach ($package in Get-AppxPackage -PackageTypeFilter Main) {
        try {
            $manifest = Get-AppxPackageManifest -Package $package.PackageFullName
            $tasks = $manifest.SelectNodes("//*[local-name()='Extension' and @Category='windows.startupTask']/*[local-name()='StartupTask']")
            foreach ($task in $tasks) {
                $id = $task.GetAttribute('TaskId')
                $path = "Software\Classes\Local Settings\Software\Microsoft\Windows\CurrentVersion\AppModel\SystemAppData\$($package.PackageFamilyName)\$id"
                $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey($path)
                $state = $null
                $userEnabledOnce = $null
                if ($key) {
                    try {
                        $state = $key.GetValue('State')
                        $userEnabledOnce = $key.GetValue('UserEnabledStartupOnce')
                    } finally { $key.Dispose() }
                }
                $application = $task.SelectSingleNode("ancestor::*[local-name()='Application'][1]")
                $visual = if ($application) { $application.SelectSingleNode("./*[local-name()='VisualElements']") }
                $logo = if ($visual) { $visual.GetAttribute('Square44x44Logo') }
                $label = $task.GetAttribute('DisplayName')
                if (!$label -or $label -like 'ms-resource:*') {
                    $label = if ($application) {
                        $startNames["$($package.PackageFamilyName)!$($application.GetAttribute('Id'))"]
                    }
                    if (!$label) { $label = $package.Name }
                }
                $publisher = [string]$manifest.Package.Properties.PublisherDisplayName
                if (!$publisher -or $publisher -like 'ms-resource:*') {
                    $publisher = if ($package.Publisher -match '(?:^|,\s*)O=([^,]+)') {
                        $Matches[1].Trim('"')
                    } else { 'Unknown' }
                }
                $status = switch ($state) {
                    0 { 'Disabled' }
                    1 { 'Disabled' }
                    2 {
                        if ($null -ne $userEnabledOnce -and $userEnabledOnce -eq 0) {
                            'Disabled'
                        } else {
                            'Enabled'
                        }
                    }
                    3 { 'Disabled' }
                    4 { 'Enabled' }
                    default {
                        if ($null -eq $state) {
                            if ($task.GetAttribute('Enabled') -eq 'true') { 'Enabled' } else { 'Disabled' }
                        } else { 'Unknown' }
                    }
                }
                $entries += @{name=$label; publisher=$publisher; status=$status; registry_path=$path; package_root=[string]$package.InstallLocation; package_logo=[string]$logo}
            }
        } catch { $errorsFound += @{path=$package.Name; error=$_.Exception.Message} }
    }
    ConvertTo-Json -InputObject @{entries=$entries; errors=$errorsFound} -Depth 4 -Compress
    """
    try:
        completed = subprocess.run(
            [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True, encoding="utf-8", errors="replace", timeout=45,
            creationflags=subprocess.CREATE_NO_WINDOW, check=True,
        )
        result = json.loads(completed.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        return {"entries": [], "errors": [{"path": "Installed Windows packages", "error": str(error)}]}

    for entry in result["entries"]:
        entry.update(display_name=entry["name"], scope="Current user", source="Packaged app")
    return result


def get_startup_inventory():

    result = get_startup_entries()

    for entry in result["entries"]:

        entry["status"] = get_startup_status(
            entry
        )

        enrich_startup_entry(entry)

    packaged = get_packaged_startup()
    result["entries"].extend(packaged["entries"])
    result["entries"].sort(key=lambda entry: entry["display_name"].casefold())
    result["errors"].extend(packaged["errors"])
    return result


def set_startup_status(entry, enabled):

    if get_startup_protection(entry):
        raise ValueError(
            "This entry is protected."
        )

    if (
        entry.get("view") != 0
        or entry.get("registry_path") != STARTUP_PATHS[0]
    ):
        raise ValueError(
            "Unsupported registry location."
        )

    name = entry["value_name"]

    if not name:
        raise ValueError(
            "Unnamed startup entry."
        )

    # Revalidate startup command

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        STARTUP_PATHS[0],
        0,
        winreg.KEY_READ
    ) as key:

        command, kind = winreg.QueryValueEx(
            key,
            name
        )

    if (
        command != entry["command"]
        or kind != entry["value_type"]
    ):

        raise ValueError(
            "Entry changed. Refresh and try again."
        )

    # Revalidate executable

    fresh = dict(entry, command=command)

    enrich_startup_entry(fresh)

    if (
        get_startup_protection(fresh)
        or fresh["executable"] != entry["executable"]
    ):

        raise ValueError(
            "Executable changed or is protected."
        )

    # Reject ambiguous executable paths when enabling

    if (
        enabled
        and " " in fresh["executable"]
        and not os.path.expandvars(
            command
        ).strip().startswith('"')
    ):

        raise ValueError(
            "Unquoted executable path. "
            "Manage this entry in Windows Settings."
        )

    # Startup approval location

    path = STARTUP_APPROVED_PATH + r"\Run"

    with winreg.OpenKey(
        winreg.HKEY_CURRENT_USER,
        path,
        0,
        winreg.KEY_READ
        | winreg.KEY_SET_VALUE
        | winreg.KEY_WOW64_64KEY
    ) as key:

        raw, kind = winreg.QueryValueEx(
            key,
            name
        )

        current = decode_startup_status(
            raw,
            kind
        )

        if (
            current != entry["status"]
            or current not in ("Enabled", "Disabled")
        ):

            raise ValueError(
                "Status changed or is unknown. "
                "Refresh first."
            )

        state = int.from_bytes(
            raw[:4],
            "little"
        )

        target = (
            state & ~1
            if enabled
            else state | 1
        )

        if state == target:
            return

        if enabled:

            timestamp = 0

        else:

            timestamp = (
                time.time_ns() // 100
                + 116444736000000000
            )

        new_data = (
            target.to_bytes(4, "little")
            + timestamp.to_bytes(8, "little")
        )

        winreg.SetValueEx(
            key,
            name,
            0,
            winreg.REG_BINARY,
            new_data
        )
