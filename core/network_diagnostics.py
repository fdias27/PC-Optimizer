import http.client
import socket
import ssl
from time import monotonic

from core.error_log import log_error
from core.https_context import https_context
from core.network_monitor import adapter_details


def diagnose(name):
    rows = []
    try:
        details, warning = adapter_details(name)
        up = details.get("Status")
        rows.append(("Adapter", "Pass" if up == "Up" else "Warning", up or "Unavailable"))
        for key in ("IPv4", "IPv6", "IPv4 gateway", "DNS servers"):
            value = details.get(key, "Unavailable")
            rows.append((key, "Info", value))
        if warning:
            rows.append(("Configuration", "Warning", warning))
    except Exception as error:
        log_error()
        rows.append(("Adapter", "Warning", str(error)))
    host = "example.com"
    try:
        start = monotonic()
        sock = socket.create_connection((host, 443), timeout=6)
        rows.append(("DNS / TCP", "Pass", f"Resolved and connected | {(monotonic()-start)*1000:.0f} ms"))
    except socket.gaierror as error:
        rows.append(("DNS resolution", "Warning", str(error)))
        return rows
    except OSError as error:
        rows.append(("TCP connection", "Warning", str(error)))
        return rows
    try:
        with sock:
            with https_context().wrap_socket(sock, server_hostname=host) as secure:
                rows.append(("TLS certificate", "Pass", secure.version()))
                secure.sendall(b"HEAD / HTTP/1.1\r\nHost: example.com\r\nConnection: close\r\n\r\n")
                response = http.client.HTTPResponse(secure, method="HEAD")
                response.begin()
                rows.append(("HTTP response", "Pass" if 200 <= response.status < 400 else "Warning", f"HTTP {response.status}"))
    except ssl.SSLCertVerificationError as error:
        rows.append(("TLS certificate", "Warning", f"{error.verify_message}. TCP connectivity succeeded; HTTPS trust could not be verified."))
    except (OSError, http.client.HTTPException) as error:
        rows.append(("HTTPS response", "Warning", str(error)))
    return rows
