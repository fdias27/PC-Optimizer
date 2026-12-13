"""Read Windows power status without changing power settings."""
import ctypes as ct


class Status(ct.Structure):
    _fields_ = [
        ("ac", ct.c_ubyte), ("flags", ct.c_ubyte),
        ("percent", ct.c_ubyte), ("saver", ct.c_ubyte),
        ("remaining", ct.c_uint32), ("full", ct.c_uint32),
    ]


def describe(s):
    source = "Plugged in" if s.ac == 1 else "Power source unknown"
    if s.flags != 255 and s.flags & 128:
        return source, "No battery detected"
    if s.ac == 0:
        source = "On battery" if s.percent <= 100 or s.flags != 255 else "Unplugged"
    details = [f"Battery {s.percent}%" if s.percent <= 100 else "Battery level unavailable"]
    if s.flags != 255 and s.flags & 8 and s.ac != 0:
        details.append("Charging")
    elif s.ac == 0 and 0 < s.remaining < 0xFFFFFFFF:
        minutes = max(1, round(s.remaining / 60))
        hours, minutes = divmod(minutes, 60)
        details.append(f"About {hours}h {minutes:02d}m left" if hours else f"About {minutes} min left")
    if s.saver == 1:
        details.append("Energy saver on")
    return source, "   |   ".join(details)


def read_power_status():
    try:
        read = ct.WinDLL("kernel32").GetSystemPowerStatus
        read.argtypes = [ct.POINTER(Status)]
        read.restype = ct.c_int
        status = Status()
        if read(ct.byref(status)):
            return describe(status)
    except (OSError, AttributeError):
        pass
    return "Power status unavailable", "Windows did not provide a reading."
