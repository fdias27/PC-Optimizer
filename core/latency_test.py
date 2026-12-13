"""IPv4 ICMP latency measurements using the Windows IP Helper API."""
import ctypes as ct
from ctypes import wintypes as w
import ipaddress
from statistics import mean
from time import sleep


class ReplyPrefix(ct.Structure):
    _fields_ = [("address", w.DWORD), ("status", w.DWORD), ("rtt", w.DWORD)]


def summarize(samples):
    successful = [s["ms"] for s in samples if s["ms"] is not None]
    consecutive = [abs(b["ms"] - a["ms"]) for a, b in zip(samples, samples[1:])
                   if a["ms"] is not None and b["ms"] is not None]
    return {
        "average": mean(successful) if successful else None,
        "minimum": min(successful) if successful else None,
        "maximum": max(successful) if successful else None,
        "jitter": mean(consecutive) if consecutive else None,
        "loss": (len(samples) - len(successful)) * 100 / len(samples) if samples else None,
    }


def validate_target(value):
    ip = ipaddress.IPv4Address(value.strip())
    if ip.is_unspecified or ip.is_multicast or int(ip) == 0xffffffff:
        raise ValueError("Choose a unicast IPv4 address.")
    return ip


def test_latency(target, count=10):
    ip = validate_target(target)
    if not 1 <= count <= 20:
        raise ValueError("Invalid sample count.")
    dll = ct.WinDLL("iphlpapi.dll", use_last_error=True)
    create = dll.IcmpCreateFile
    create.argtypes = []
    create.restype = w.HANDLE
    close = dll.IcmpCloseHandle
    close.argtypes = [w.HANDLE]
    close.restype = w.BOOL
    send = dll.IcmpSendEcho
    send.argtypes = [w.HANDLE, w.DWORD, ct.c_void_p, w.WORD, ct.c_void_p, ct.c_void_p, w.DWORD, w.DWORD]
    send.restype = w.DWORD
    handle = create()
    if not handle or handle == ct.c_void_p(-1).value:
        raise ct.WinError(ct.get_last_error())
    samples = []
    payload = ct.create_string_buffer(b"PCOptimizer")
    try:
        for i in range(count):
            reply = ct.create_string_buffer(512)
            ct.set_last_error(0)
            result = send(handle, int.from_bytes(ip.packed, "little"), payload, len(payload.raw) - 1, None, reply, ct.sizeof(reply), 1000)
            header = ReplyPrefix.from_buffer_copy(reply)
            status = header.status if result else ct.get_last_error()
            if not result and not 11000 <= status < 12000:
                raise ct.WinError(status)
            ms = float(header.rtt) if result and status == 0 else None
            samples.append({"ms": ms, "status": "Reply" if ms is not None else "Timeout" if status == 11010 else f"No echo ({status})"})
            if i + 1 < count:
                sleep(0.4)
    finally:
        close(handle)
    return {"target": str(ip), "samples": samples, **summarize(samples)}
