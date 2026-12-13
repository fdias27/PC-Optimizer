import ctypes
from ctypes import wintypes

from core.dxgi_monitor import LUID


class OpenAdapter(ctypes.Structure):

    _fields_ = [
        ("AdapterLuid", LUID),
        ("hAdapter", wintypes.UINT)
    ]


class CloseAdapter(ctypes.Structure):

    _fields_ = [
        ("hAdapter", wintypes.UINT)
    ]


class QueryAdapter(ctypes.Structure):

    _fields_ = [
        ("hAdapter", wintypes.UINT),
        ("Type", wintypes.UINT),
        ("pPrivateDriverData", ctypes.c_void_p),
        ("PrivateDriverDataSize", wintypes.UINT)
    ]


class AdapterPerformanceData(ctypes.Structure):

    _fields_ = [
        ("PhysicalAdapterIndex", wintypes.UINT),
        ("MemoryFrequency", ctypes.c_ulonglong),
        ("MaxMemoryFrequency", ctypes.c_ulonglong),
        ("MaxMemoryFrequencyOC", ctypes.c_ulonglong),
        ("MemoryBandwidth", ctypes.c_ulonglong),
        ("PCIEBandwidth", ctypes.c_ulonglong),
        ("FanRPM", wintypes.ULONG),
        ("Power", wintypes.ULONG),
        ("Temperature", wintypes.ULONG),
        ("PowerStateOverride", ctypes.c_ubyte)
    ]


KMTQAITYPE_ADAPTERPERFDATA = 62

gdi32 = ctypes.WinDLL("gdi32.dll")

gdi32.D3DKMTOpenAdapterFromLuid.argtypes = [
    ctypes.POINTER(OpenAdapter)
]

gdi32.D3DKMTOpenAdapterFromLuid.restype = wintypes.LONG

gdi32.D3DKMTQueryAdapterInfo.argtypes = [
    ctypes.POINTER(QueryAdapter)
]

gdi32.D3DKMTQueryAdapterInfo.restype = wintypes.LONG

gdi32.D3DKMTCloseAdapter.argtypes = [
    ctypes.POINTER(CloseAdapter)
]

gdi32.D3DKMTCloseAdapter.restype = wintypes.LONG


def get_windows_gpu_sensors(luid):

    high, low = [
        int(value, 16)
        for value in luid.split("_")
    ]

    adapter = OpenAdapter()

    adapter.AdapterLuid = LUID(
        low,
        ctypes.c_int32(high).value
    )

    status = gdi32.D3DKMTOpenAdapterFromLuid(
        ctypes.byref(adapter)
    )

    if status != 0:
        return {}

    try:

        data = AdapterPerformanceData()
        data.PhysicalAdapterIndex = 0

        query = QueryAdapter()

        query.hAdapter = adapter.hAdapter
        query.Type = KMTQAITYPE_ADAPTERPERFDATA
        query.pPrivateDriverData = ctypes.addressof(data)
        query.PrivateDriverDataSize = ctypes.sizeof(data)

        status = gdi32.D3DKMTQueryAdapterInfo(
            ctypes.byref(query)
        )

        if status != 0:
            return {}

        temperature = data.Temperature / 10

        return {
            "temperature": (
                temperature
                if 0 < temperature < 150
                else None
            )
        }

    finally:

        close = CloseAdapter(adapter.hAdapter)

        gdi32.D3DKMTCloseAdapter(
            ctypes.byref(close)
        )
