"""Read CPU telemetry in a background thread, with an isolated hardware reader."""
import ctypes
import math
import os
import re
from time import monotonic

import psutil
import pythoncom
import win32com.client
from PySide6.QtCore import QThread, Signal

from core.cpu_sensors import SensorClient
from core.preferences import cpu_monitoring
from core.error_log import log_error


def temperature(rows):
    """Prefer package/die readings, then the hottest reported CPU core."""
    candidates = []
    for identifier, name, value in rows:
        if not re.match(r"^/(?:intelcpu|amdcpu|cpu)/\d+/temperature/", identifier.lower()):
            continue
        name = name.lower().strip()
        if name in ("cpu package", "core (tdie)", "cpu die (average)", "cpu die"):
            rank = 0
        elif name in ("core (tctl/tdie)", "cpu (tctl/tdie)", "cpu cores", "core max"):
            rank = 1
        elif re.fullmatch(r"(?:cpu )?core #?\d+", name):
            rank = 2
        else:
            continue
        try:
            degrees = float(value)
        except (TypeError, ValueError):
            continue
        if 0 < degrees <= 130:
            candidates.append((rank, -degrees, name))
    if not candidates:
        return None, ""
    _, negative, label = min(candidates)
    return -negative, label


def package_power(rows):
    """Report package power only, never individual cores, GPU, TDP or limits."""
    for identifier, name, value in rows:
        if not re.fullmatch(r"/(?:intelcpu|amdcpu|cpu)/\d+/power/\d+", identifier.lower()):
            continue
        if name.strip().lower() not in ("package", "cpu package", "package power", "cpu package power"):
            continue
        try:
            watts = float(value)
        except (ValueError, TypeError):
            continue
        # A running package cannot draw zero watts. The driver reports zero
        # while access is unavailable and on the first energy sample.
        if math.isfinite(watts) and 0 < watts < 2000:
            return watts, name
    return None, ""


def query(namespace, statement, fields):
    service = win32com.client.GetObject(r"winmgmts:\\.\root" + "\\" + namespace)
    return [tuple(row.Properties_(field).Value for field in fields)
            for row in service.ExecQuery(statement, "WQL", 48)]


def power_frequency():
    # PROCESSOR_POWER_INFORMATION contains six ULONGs per logical CPU.
    count = os.cpu_count() or 1
    data = (ctypes.c_uint32 * (6 * count))()
    status = ctypes.windll.powrprof.CallNtPowerInformation(
        11, None, 0, ctypes.byref(data), ctypes.sizeof(data)
    )
    if status:
        return None
    mhz = [v for v in data[2::6] if 0 < v < 15000]
    return sum(mhz) / len(mhz) / 1000 if mhz else None


def read_frequency():
    try:
        values = query("cimv2", "SELECT PercentProcessorPerformance FROM "
                       "Win32_PerfFormattedData_Counters_ProcessorInformation "
                       "WHERE Name='_Total'", ("PercentProcessorPerformance",))
        if values:
            ghz = psutil.cpu_freq().max * float(values[0][0]) / 100000
            if math.isfinite(ghz) and 0 < ghz < 15:
                return ghz, "Estimated effective frequency (Windows performance counters)"
    except (pythoncom.com_error, OSError, AttributeError, ValueError, TypeError):
        pass
    return power_frequency(), "Windows power manager frequency (may be capped at base clock)"


class CPUWorker(QThread):
    sample = Signal(object, str, object, str, object, str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.retry_after = {}
        self.reader = SensorClient()

    def read_sensors(self):
        rows, status = self.reader.read()
        degrees, temp_name = temperature(rows)
        watts, power_name = package_power(rows)
        temp_source = f"CPU temperature | {temp_name}" if degrees is not None else status
        power_source = f"CPU package power | {power_name}" if watts is not None else status
        if degrees is not None and watts is not None:
            return degrees, temp_source, watts, power_source
        # Older WMI sensor providers are optional fallbacks for missing values.
        for provider in ("LibreHardwareMonitor", "OpenHardwareMonitor"):
            if monotonic() < self.retry_after.get(provider, 0):
                continue
            try:
                rows = query(provider, "SELECT Identifier, Name, Value FROM Sensor "
                             "WHERE SensorType='Temperature' OR SensorType='Power'",
                             ("Identifier", "Name", "Value"))
            except (pythoncom.com_error, OSError, AttributeError):
                self.retry_after[provider] = monotonic() + 15
                continue
            rows = [(key, name, value) for key, name, value in rows if key and name]
            if degrees is None:
                degrees, label = temperature(rows)
                if degrees is not None:
                    temp_source = f"{provider} | {label}"
            if watts is None:
                watts, label = package_power(rows)
                if watts is not None:
                    power_source = f"CPU package power | {provider} | {label}"
            if degrees is not None and watts is not None:
                break
        return degrees, temp_source, watts, power_source

    def run(self):
        speed = degrees = watts = None
        clock_source = sensor = power_source = "Unavailable"
        try:
            pythoncom.CoInitialize()
            try:
                try:
                    speed, clock_source = read_frequency()
                except Exception:
                    log_error()
                if cpu_monitoring():
                    degrees, sensor, watts, power_source = self.read_sensors()
                else:
                    sensor = power_source = "CPU monitoring is turned off in Settings."
            finally:
                pythoncom.CoUninitialize()
        except Exception:
            log_error()
        self.sample.emit(speed, clock_source, degrees, sensor, watts, power_source)
