"""Read PC Optimizer CPU telemetry from the local on-demand Windows service."""
import ctypes
import json
import struct
import sys
from ctypes import wintypes
from pathlib import Path
from time import monotonic

import pywintypes
import win32event
import win32service

_SIZE = 65536
_SERVICE = "PCOptimizerCpuReader"
_MAP = r"Global\PCOptimizer.Cpu.v2.Readings"
_PULSE = r"Global\PCOptimizer.Cpu.v2.Active"
_FILE_MAP_READ = 4
_WAIT = "Waiting for CPU temperature and power."
_REPAIR = "CPU monitoring is unavailable. Run PC Optimizer Setup again to repair it."
_OPT_IN = "To see CPU temperature and power, run PC Optimizer Setup and select CPU monitoring."

_kernel = ctypes.WinDLL("kernel32", use_last_error=True)
_open = _kernel.OpenFileMappingW
_open.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
_open.restype = wintypes.HANDLE
_map = _kernel.MapViewOfFile
_map.argtypes = (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t)
_map.restype = wintypes.LPVOID
_unmap = _kernel.UnmapViewOfFile
_unmap.argtypes = (wintypes.LPCVOID,)
_close = _kernel.CloseHandle
_close.argtypes = (wintypes.HANDLE,)


def ensure_service():
    """Only request start and status rights. Never elevate or install from the UI."""
    manager = win32service.OpenSCManager(None, None, win32service.SC_MANAGER_CONNECT)
    try:
        rights = win32service.SERVICE_START | win32service.SERVICE_QUERY_STATUS
        service = win32service.OpenService(manager, _SERVICE, rights)
        try:
            if win32service.QueryServiceStatus(service)[1] == win32service.SERVICE_STOPPED:
                try:
                    win32service.StartService(service, None)
                except pywintypes.error as exc:
                    if exc.winerror != 1056:  # Another client started it concurrently.
                        raise
        finally:
            win32service.CloseServiceHandle(service)
    finally:
        win32service.CloseServiceHandle(manager)


def snapshot():
    """Release both handles on each poll so a stopped service can recreate them."""
    handle = _open(_FILE_MAP_READ, False, _MAP)
    if not handle:
        code = ctypes.get_last_error()
        if code == 2:
            return None
        raise ctypes.WinError(code)
    try:
        address = _map(handle, _FILE_MAP_READ, 0, 0, _SIZE)
        if not address:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            pulse = win32event.OpenEvent(win32event.EVENT_MODIFY_STATE, False, _PULSE)
            try:
                win32event.SetEvent(pulse)
            finally:
                pulse.Close()
            # Copy the frame between two reads of its sequence counter.
            for _ in range(3):
                first = ctypes.string_at(address, 4)
                data = ctypes.string_at(address, _SIZE)
                if first == data[:4] == ctypes.string_at(address, 4) and not data[0] & 1:
                    return data
            return b""
        finally:
            _unmap(address)
    finally:
        _close(handle)


def decode_frame(channel):
    if len(channel) < 8:
        return None
    version, length = struct.unpack_from("<II", channel)
    if not version or version % 2 or not (0 < length <= min(len(channel), _SIZE) - 8):
        return None
    data = channel[8:8 + length]
    if struct.unpack_from("<I", channel)[0] != version:
        return None
    try:
        sample = json.loads(data)
    except (ValueError, RecursionError):
        return None
    if not isinstance(sample, dict):
        return None
    if "error" in sample:
        return version, [], "CPU reader failed. Run PC Optimizer Setup again to repair CPU sensors."
    rows = sample.get("rows")
    if not isinstance(rows, list):
        return None
    valid = [item for item in rows if isinstance(item, list) and len(item) == 3
             and isinstance(item[0], str) and isinstance(item[1], str)
             and type(item[2]) in (int, float) and -2000 <= item[2] <= 2000]
    return version, valid, "No reading available. Restart Windows if you just installed CPU monitoring. Some processors do not report this value."


class SensorClient:
    """Poll in the CPU worker. Missing service or data never blocks the dashboard."""

    def __init__(self):
        self.enabled = not getattr(sys, "frozen", False) or (
            Path(sys.executable).parent / "cpu-enabled.flag"
        ).is_file()
        self.pause_until = 0
        self.retry_after = 0
        self.last = 0
        self.version = 0
        self.cached = []
        self.status = _WAIT

    def _reset(self, status):
        self.cached = []
        self.last = 0
        self.version = 0
        self.status = status
        return [], status

    def read(self):
        if not self.enabled:
            return [], _OPT_IN
        now = monotonic()
        if now < self.pause_until:
            return [], self.status
        try:
            data = snapshot()
            if data is None:
                if now >= self.retry_after:
                    self.retry_after = now + 3
                    ensure_service()
                    self.status = _WAIT
                return self._reset(self.status if self.status == _REPAIR else _WAIT)
        except (OSError, pywintypes.error):
            self.retry_after = now + 15
            return self._reset(_REPAIR)

        frame = decode_frame(data)
        if not self.version and not frame:
            if not self.last:
                self.last = now
        if frame and frame[0] != self.version:
            self.version, self.cached, self.status = frame
            self.last = now
            self.retry_after = 0
        if self.last and now - self.last > 8:
            # Let the service expire its idle lease, then reconnect automatically.
            self.pause_until = now + 18
            return self._reset("CPU monitoring is reconnecting automatically.")
        return self.cached, self.status
