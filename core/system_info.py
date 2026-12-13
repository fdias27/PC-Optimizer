import json
import platform
import subprocess
from core.windows_tools import POWERSHELL
import winreg
from datetime import datetime

import psutil


def run_powershell(command, timeout=15):

    result = subprocess.run(
        [
            POWERSHELL,
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)\n" + command
        ],
        capture_output=True,
        text=True,
        encoding="utf-8-sig",
        errors="replace",
        timeout=timeout,
        check=True,
        creationflags=subprocess.CREATE_NO_WINDOW
    )

    return result.stdout.strip()


def get_processor_specs():

    registry_path = r"HARDWARE\DESCRIPTION\System\CentralProcessor\0"

    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, registry_path) as key:
        name = winreg.QueryValueEx(key, "ProcessorNameString")[0]
        vendor = winreg.QueryValueEx(key, "VendorIdentifier")[0]
        frequency = winreg.QueryValueEx(key, "~MHz")[0]

    manufacturers = {
        "AuthenticAMD": "AMD",
        "GenuineIntel": "Intel"
    }

    return {
        "Processor": name.strip(),
        "Manufacturer": manufacturers.get(vendor, vendor),
        "Architecture": platform.machine(),
        "Physical Cores": psutil.cpu_count(logical=False),
        "Logical Processors": psutil.cpu_count(logical=True),
        "Nominal Frequency": f"{frequency / 1000:.2f} GHz"
    }


def _field(value, fallback="Unknown"):
    return (str(value).strip() if value is not None else "") or fallback


def _positive(value):
    try:
        n = int(str(value).strip())
        return n if n > 0 else None
    except ValueError:
        return None


def _inventory(raw, key, unit, divisor, describe):
    try:
        items = json.loads((raw or "").strip().lstrip(chr(65279)) or "null")
    except json.JSONDecodeError:
        items = None
    if not isinstance(items, list):
        items = [items]
    rows = []
    sizes = []
    for item in items:
        if not isinstance(item, dict) or not item:
            continue
        size = _positive(item.get(key))
        if size:
            sizes.append(size)
        capacity = f"{size / divisor:,.2f}".rstrip("0").rstrip(".") + " " + unit if size else "Unknown"
        rows.append(describe(item, capacity))
    complete = bool(rows) and len(sizes) == len(items)
    return {
        "modules": rows,
        "count": len(rows),
        "total": sum(sizes) / divisor if complete else None,
        "known_total": sum(sizes) / divisor,
        "partial": not complete,
    }


def get_memory_specs():

    command = """
    Get-CimInstance Win32_PhysicalMemory |
    Select-Object DeviceLocator, Manufacturer,
    PartNumber, Capacity, Speed,
    ConfiguredClockSpeed, SMBIOSMemoryType |
    ConvertTo-Json
    """

    result = run_powershell(command)

    memory_types = {
    0: "Unknown",
    1: "Other",
    2: "DRAM",
    3: "Synchronous DRAM",
    15: "SDRAM",
    18: "RDRAM",
    20: "DDR",
    21: "DDR2",
    22: "DDR2 FB-DIMM",
    24: "DDR3",
    25: "FBD2",
    26: "DDR4",
    27: "LPDDR",
    28: "LPDDR2",
    29: "LPDDR3",
    30: "LPDDR4",
    34: "DDR5",
    35: "LPDDR5"
}

    def describe(module, capacity):
        speed = _positive(module.get("ConfiguredClockSpeed"))
        return {
            "Slot": _field(module.get("DeviceLocator")),
            "Manufacturer": _field(module.get("Manufacturer")),
            "Part Number": _field(module.get("PartNumber")),
            "Capacity": capacity,
            "Memory Type": memory_types.get(_positive(module.get("SMBIOSMemoryType")), "Unknown"),
            "Configured Speed": f"{speed} MT/s" if speed else "Unknown"
        }

    return _inventory(result, "Capacity", "GB", 1024 ** 3, describe)


def get_storage_specs():

    command = """
    $physical = @(Get-PhysicalDisk -ErrorAction SilentlyContinue)

    Get-Disk -ErrorAction Stop | Sort-Object Number | ForEach-Object {
        $disk = $_

        $match = @($physical | Where-Object {
            $_.FriendlyName -eq $disk.FriendlyName -and
            $_.Size -eq $disk.Size
        })

        $media = "Unknown"

        if ($match.Count -eq 1) {
            $media = [string]$match[0].MediaType
        }

        try {
            $volumes = Get-Partition -DiskNumber $disk.Number -ErrorAction Stop |
            Where-Object { $_.DriveLetter -match '[A-Z]' } |
            ForEach-Object { "$($_.DriveLetter):" }
        } catch { $volumes = "Unknown" }

        [PSCustomObject]@{
            Number = $disk.Number
            Model = $disk.FriendlyName
            Type = $media
            Interface = [string]$disk.BusType
            Size = $disk.Size
            Firmware = $disk.FirmwareVersion
            Volumes = $volumes -join ", "
        }
    } | ConvertTo-Json
    """

    result = run_powershell(command, timeout=20)

    def describe(disk, capacity):
        return {
            "Disk Number": _field(disk.get("Number")),
            "Model": _field(disk.get("Model")),
            "Drive Type": _field(disk.get("Type")),
            "Interface": _field(disk.get("Interface")),
            "Capacity": capacity,
            "Firmware": _field(disk.get("Firmware")),
            "Volumes": _field(disk.get("Volumes"), "No drive letter" if disk.get("Volumes") == "" else "Unknown")
        }

    return _inventory(result, "Size", "GB", 10 ** 9, describe)


def get_motherboard_specs():

    registry_path = r"HARDWARE\DESCRIPTION\System\BIOS"

    fields = {
        "Manufacturer": "BaseBoardManufacturer",
        "Model": "BaseBoardProduct",
        "Board Revision": "BaseBoardVersion",
        "BIOS Vendor": "BIOSVendor",
        "BIOS Version": "BIOSVersion",
        "BIOS Release Date": "BIOSReleaseDate"
    }

    specs = {}

    for label, field in fields.items():

        try:
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                registry_path
            ) as key:

                value = str(winreg.QueryValueEx(key, field)[0]).strip()

        except OSError:
            value = ""

        if value.lower() in (
            "",
            "none",
            "default string",
            "unknown",
            "to be filled by o.e.m."
        ):
            value = "Unavailable"

        specs[label] = value

    return specs


def get_os_specs():

    registry_path = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"

    with winreg.OpenKey(
        winreg.HKEY_LOCAL_MACHINE,
        registry_path
    ) as key:

        def read(name):
            try:
                return winreg.QueryValueEx(key, name)[0]
            except OSError:
                return None

        edition = read("EditionID")
        version = read("DisplayVersion")
        build = read("CurrentBuild")
        revision = read("UBR")
        installed = read("InstallDate")

    if installed:
        install_date = datetime.fromtimestamp(
            installed
        ).strftime("%d %b %Y")
    else:
        install_date = "Unavailable"

    return {
        "Operating System": f"Windows {platform.win32_ver()[0]}",
        "Edition": edition or "Unavailable",
        "Version": version or "Unavailable",
        "OS Build": (
            f"{build}.{revision}"
            if build and revision is not None
            else build or "Unavailable"
        ),
        "Architecture": platform.machine(),
        "Installation Date": install_date
    }
