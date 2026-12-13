import ctypes
import uuid
from ctypes import wintypes


class GUID(ctypes.Structure):

    _fields_ = [
        ("Data1", wintypes.DWORD),
        ("Data2", wintypes.WORD),
        ("Data3", wintypes.WORD),
        ("Data4", ctypes.c_ubyte * 8)
    ]


class LUID(ctypes.Structure):

    _fields_ = [
        ("LowPart", wintypes.DWORD),
        ("HighPart", wintypes.LONG)
    ]


class DXGI_ADAPTER_DESC1(ctypes.Structure):

    _fields_ = [
        ("Description", wintypes.WCHAR * 128),
        ("VendorId", wintypes.UINT),
        ("DeviceId", wintypes.UINT),
        ("SubSysId", wintypes.UINT),
        ("Revision", wintypes.UINT),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", LUID),
        ("Flags", wintypes.UINT)
    ]


def com_method(pointer, index, restype, *argtypes):

    vtable = ctypes.cast(
        pointer,
        ctypes.POINTER(
            ctypes.POINTER(ctypes.c_void_p)
        )
    ).contents

    prototype = ctypes.WINFUNCTYPE(
        restype,
        ctypes.c_void_p,
        *argtypes
    )

    return prototype(vtable[index])


def release(pointer):

    if pointer.value:
        method = com_method(
            pointer, 2, wintypes.ULONG
        )

        method(pointer)


def get_dxgi_adapters():

    dxgi = ctypes.WinDLL("dxgi.dll")

    create_factory = dxgi.CreateDXGIFactory1

    create_factory.argtypes = [
        ctypes.POINTER(GUID),
        ctypes.POINTER(ctypes.c_void_p)
    ]

    create_factory.restype = ctypes.c_long

    iid = GUID.from_buffer_copy(
        uuid.UUID(
            "770aae78-f26f-4dba-a829-253c83d1b387"
        ).bytes_le
    )

    factory = ctypes.c_void_p()

    result = create_factory(
        ctypes.byref(iid),
        ctypes.byref(factory)
    )

    if result < 0:
        raise OSError(
            f"DXGI factory error: {result:#x}"
        )

    adapters = []

    manufacturers = {
        0x10DE: "NVIDIA",
        0x1002: "AMD",
        0x8086: "Intel",
        0x1414: "Microsoft"
    }

    try:

        enum_adapters = com_method(
            factory,
            12,
            ctypes.c_long,
            wintypes.UINT,
            ctypes.POINTER(ctypes.c_void_p)
        )

        index = 0

        while True:

            adapter = ctypes.c_void_p()

            result = enum_adapters(
                factory,
                index,
                ctypes.byref(adapter)
            )

            if (result & 0xFFFFFFFF) == 0x887A0002:
                break

            if result < 0:
                raise OSError(
                    f"DXGI enumeration error: {result:#x}"
                )

            try:

                description = DXGI_ADAPTER_DESC1()

                get_desc = com_method(
                    adapter,
                    10,
                    ctypes.c_long,
                    ctypes.POINTER(DXGI_ADAPTER_DESC1)
                )

                result = get_desc(
                    adapter,
                    ctypes.byref(description)
                )

                if result >= 0:

                    high = (
                        description.AdapterLuid.HighPart
                        & 0xFFFFFFFF
                    )

                    low = description.AdapterLuid.LowPart

                    luid = (
                        f"0x{high:08x}_0x{low:08x}"
                    )

                    adapters.append({
                        "name": description.Description,
                        "manufacturer": manufacturers.get(
                            description.VendorId,
                            "Unknown"
                        ),
                        "luid": luid,
                        "dedicated_memory": (
                            description.DedicatedVideoMemory
                        ),
                        "shared_memory": (
                            description.SharedSystemMemory
                        ),
                        "software_adapter": bool(
                            description.Flags & 2
                        )
                    })

            finally:
                release(adapter)

            index += 1

    finally:
        release(factory)

    return adapters
