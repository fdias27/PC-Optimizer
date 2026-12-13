import ctypes
from ctypes import wintypes

PDH_FMT_DOUBLE = 0x00000200
PDH_MORE_DATA = 0x800007D2

pdh = ctypes.WinDLL("pdh.dll")


class CounterValue(ctypes.Structure):

    _fields_ = [
        ("status", wintypes.DWORD),
        ("value", ctypes.c_double)
    ]


class CounterItem(ctypes.Structure):

    _fields_ = [
        ("name", wintypes.LPWSTR),
        ("data", CounterValue)
    ]


pdh.PdhOpenQueryW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_void_p)
]

pdh.PdhAddEnglishCounterW.argtypes = [
    ctypes.c_void_p,
    wintypes.LPCWSTR,
    ctypes.c_size_t,
    ctypes.POINTER(ctypes.c_void_p)
]

pdh.PdhCollectQueryData.argtypes = [
    ctypes.c_void_p
]

pdh.PdhGetFormattedCounterArrayW.argtypes = [
    ctypes.c_void_p,
    wintypes.DWORD,
    ctypes.POINTER(wintypes.DWORD),
    ctypes.POINTER(wintypes.DWORD),
    ctypes.c_void_p
]

pdh.PdhCloseQuery.argtypes = [
    ctypes.c_void_p
]


def check_status(status):

    if status != 0:
        raise OSError(
            f"PDH error: 0x{status & 0xFFFFFFFF:08X}"
        )


class PDHMonitor:

    def __init__(self):

        self.query = ctypes.c_void_p()
        self.counters = {}

        check_status(
            pdh.PdhOpenQueryW(
                None,
                0,
                ctypes.byref(self.query)
            )
        )

    def add_counter(self, name, path):

        counter = ctypes.c_void_p()

        check_status(
            pdh.PdhAddEnglishCounterW(
                self.query,
                path,
                0,
                ctypes.byref(counter)
            )
        )

        self.counters[name] = counter

    def collect(self):

        check_status(
            pdh.PdhCollectQueryData(self.query)
        )

    def read_counter(self, name):

        counter = self.counters[name]

        for _ in range(3):

            size = wintypes.DWORD(0)
            count = wintypes.DWORD(0)

            status = pdh.PdhGetFormattedCounterArrayW(
                counter,
                PDH_FMT_DOUBLE,
                ctypes.byref(size),
                ctypes.byref(count),
                None
            )

            if status == 0 and count.value == 0:
                return []

            if (status & 0xFFFFFFFF) != PDH_MORE_DATA:
                check_status(status)

            buffer = ctypes.create_string_buffer(
                size.value
            )

            status = pdh.PdhGetFormattedCounterArrayW(
                counter,
                PDH_FMT_DOUBLE,
                ctypes.byref(size),
                ctypes.byref(count),
                buffer
            )

            if (status & 0xFFFFFFFF) != PDH_MORE_DATA:
                check_status(status)
                break

        else:
            raise OSError("PDH counter buffer changed")

        items = ctypes.cast(
            buffer,
            ctypes.POINTER(CounterItem)
        )

        return [
            {
                "name": items[index].name,
                "value": items[index].data.value
            }
            for index in range(count.value)
            if items[index].data.status in (0, 1)
        ]

    def close(self):

        if self.query.value:

            pdh.PdhCloseQuery(self.query)

            self.query = ctypes.c_void_p()
            self.counters.clear()
