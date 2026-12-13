import json
import socket
import subprocess
from time import monotonic

import psutil

from core.error_log import log_error
from core.system_info import run_powershell


def read_network():
    stats = psutil.net_if_stats()
    addresses = psutil.net_if_addrs()
    counters = psutil.net_io_counters(pernic=True, nowrap=False)
    rows = {}
    for name in sorted(set(stats) | set(addresses) | set(counters), key=str.casefold):
        status = stats.get(name)
        io = counters.get(name)
        ips = [a.address for a in addresses.get(name, []) if a.family in (socket.AF_INET, socket.AF_INET6)]
        rows[name] = {
            "up": status.isup if status else None,
            "speed": status.speed if status and status.speed > 0 else None,
            "ips": ips,
            "received": io.bytes_recv if io else None,
            "sent": io.bytes_sent if io else None,
        }
    return {"time": monotonic(), "adapters": rows}


def rates(previous, current, name):
    if not previous:
        return None, None
    old = previous["adapters"].get(name)
    new = current["adapters"].get(name)
    elapsed = current["time"] - previous["time"]
    if not old or not new or elapsed <= 0:
        return None, None
    result = []
    for key in ("received", "sent"):
        a, b = old[key], new[key]
        result.append((b - a) * 8 / elapsed / 1e6 if a is not None and b is not None and b >= a else None)
    return tuple(result)


def adapter_details(name):
    addresses = psutil.net_if_addrs().get(name)
    if addresses is None:
        raise ValueError("Adapter no longer available.")
    details = {"Adapter": name}
    for family, label in ((socket.AF_INET, "IPv4"), (socket.AF_INET6, "IPv6"), (psutil.AF_LINK, "MAC address")):
        entries = [a for a in addresses if a.family == family]
        details[label] = "\n".join(a.address for a in entries) or "Unavailable"
        if family != psutil.AF_LINK:
            details[label + " netmask"] = "\n".join(a.netmask or "Unavailable" for a in entries) or "Unavailable"
    stats = psutil.net_if_stats().get(name)
    if stats:
        details["Status"] = "Up" if stats.isup else "Down"
        details["Link speed"] = f"{stats.speed} Mbps" if stats.speed > 0 else "Unavailable"
        details["MTU"] = str(stats.mtu)
    command = """
    $ErrorActionPreference = 'Stop'
    $rows = @(Get-NetIPConfiguration -All | ForEach-Object {
        $cfg = $_
        $dhcp = @(Get-NetIPInterface -InterfaceIndex $cfg.InterfaceIndex -AddressFamily IPv4)
        [PSCustomObject]@{
            Name = $cfg.InterfaceAlias
            Gateway4 = @($cfg.IPv4DefaultGateway | ForEach-Object {$_.NextHop})
            Gateway6 = @($cfg.IPv6DefaultGateway | ForEach-Object {$_.NextHop})
            DNS = @($cfg.DNSServer | ForEach-Object {$_.ServerAddresses})
            DHCP = @($dhcp | ForEach-Object {[string]$_.Dhcp})
        }
    })
    ConvertTo-Json -InputObject $rows -Depth 5 -Compress
    """
    warning = ""
    for label in ("IPv4 gateway", "IPv6 gateway", "DNS servers", "IPv4 DHCP"):
        details[label] = "Unavailable"
    try:
        rows = json.loads(run_powershell(command))
        match = next((r for r in rows if str(r.get("Name", "")).casefold() == name.casefold()), None)
        if match:
            for label, key in (("IPv4 gateway", "Gateway4"), ("IPv6 gateway", "Gateway6"), ("DNS servers", "DNS"), ("IPv4 DHCP", "DHCP")):
                values = match.get(key) or []
                if isinstance(values, str):
                    values = [values]
                details[label] = "\n".join(str(v) for v in values if v) or "None configured"
        else:
            warning = "Windows did not return IP configuration for this adapter."
    except subprocess.CalledProcessError as error:
        warning = "IP configuration unavailable: " + ((error.stderr or "").strip().splitlines() or ["Windows rejected the query."])[0]
    except Exception as error:
        log_error()
        warning = "IP configuration unavailable: " + str(error)
    return details, warning
