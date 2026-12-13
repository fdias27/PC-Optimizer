import http.client
import os
from concurrent.futures import CancelledError, ThreadPoolExecutor
from math import ceil
from statistics import median
from threading import Barrier
from time import monotonic
from uuid import uuid4

from core.error_log import log_error
from core.https_context import https_context

SERVERS = (
    ("London, UK", "lon.speedtest.clouvider.net"),
    ("Amsterdam, Netherlands", "ams.speedtest.clouvider.net"),
    ("Frankfurt, Germany", "fra.speedtest.clouvider.net"),
    ("Amsterdam, Netherlands (Sharktech)", "amsspeed.sharktech.net"),
)
STREAMS = 8
DOWNLOAD_MIB = 64
UPLOAD_MIB = 16
UPLOAD_CHUNK = 1024**2
ROUNDS = 3
ROUND_DOWNLOAD_MIB = 32
ROUND_UPLOAD_MIB = 8
MAX_MIB = ROUNDS * STREAMS * (ROUND_DOWNLOAD_MIB + ROUND_UPLOAD_MIB)


MAX_MB = ceil(MAX_MIB * 1024**2 / 1_000_000)


def checkpoint(cancel):
    if cancel is not None and cancel.is_set():
        raise CancelledError()


def probe(server, report_error=False, cancel=None):
    checkpoint(cancel)
    conn = http.client.HTTPSConnection(server[1], timeout=5, context=https_context())
    try:
        conn.connect()
        samples = []
        for _ in range(3):
            checkpoint(cancel)
            start = monotonic()
            conn.request("GET", "/backend/empty.php?r=" + uuid4().hex)
            response = conn.getresponse()
            if response.status != 200 or response.read(1024):
                return None
            samples.append((monotonic() - start) * 1000)
        return median(samples)
    except (OSError, http.client.HTTPException) as error:
        if report_error:
            return str(error)
        return None
    finally:
        conn.close()


def select_server(progress=lambda _: None, cancel=None):
    checkpoint(cancel)
    with ThreadPoolExecutor(max_workers=len(SERVERS)) as pool:
        scores = list(pool.map(lambda server: probe(server, report_error=True, cancel=cancel), SERVERS))
    checkpoint(cancel)
    available = [(score, server) for server, score in zip(SERVERS, scores)
                 if isinstance(score, (float, int))]
    if not available:
        details = [f"{server[0]}: {score}" for server, score in zip(SERVERS, scores) if isinstance(score, str)]
        raise OSError("No supported HTTPS speed test server is reachable." + ("\n" + "\n".join(details) if details else ""))
    latency, server = min(available)
    return server, latency


def transfer(server, direction, barrier, payload, download_mib=DOWNLOAD_MIB, cancel=None):
    conn = http.client.HTTPSConnection(server[1], timeout=8, context=https_context())
    try:
        checkpoint(cancel)
        conn.connect()
        checkpoint(cancel)
        barrier.wait(timeout=12)
        checkpoint(cancel)
        start = monotonic()
        if direction == "download":
            size = download_mib * 1024**2
            conn.request("GET", f"/backend/garbage.php?ckSize={download_mib}&r=" + uuid4().hex,
                         headers={"Accept-Encoding": "identity", "Cache-Control": "no-cache"})
            response = conn.getresponse()
            if response.status != 200 or "application/octet-stream" not in response.getheader("Content-Type", "").lower():
                raise OSError(f"Unexpected download response (HTTP {response.status}).")
            count = 0
            while count < size:
                checkpoint(cancel)
                if monotonic() - start > 45:
                    raise TimeoutError("Download timed out.")
                chunk = response.read1(min(65536, size - count))
                if not chunk:
                    raise OSError("Incomplete download.")
                count += len(chunk)
        else:
            count = 0
            for offset in range(0, len(payload), UPLOAD_CHUNK):
                checkpoint(cancel)
                if monotonic() - start > 45:
                    raise TimeoutError("Upload timed out.")
                chunk = payload[offset:offset + UPLOAD_CHUNK]
                conn.request("POST", "/backend/empty.php?r=" + uuid4().hex,
                             body=chunk, headers={"Content-Type": "application/octet-stream"})
                response = conn.getresponse()
                if response.status not in (200, 204):
                    raise OSError(f"Upload rejected (HTTP {response.status}).")
                if response.read(4096):
                    raise OSError("Unexpected upload response.")
                count += len(chunk)

        return count, start, monotonic()
    except Exception:
        barrier.abort()
        raise
    finally:
        conn.close()


def measure(server, direction, streams=STREAMS, sample_mib=None, cancel=None):
    checkpoint(cancel)
    sample_mib = sample_mib or (DOWNLOAD_MIB if direction == "download" else UPLOAD_MIB)
    payload = os.urandom(sample_mib * 1024**2) if direction == "upload" else None
    barrier = Barrier(streams)
    with ThreadPoolExecutor(max_workers=streams) as pool:
        jobs = [pool.submit(transfer, server, direction, barrier, payload, sample_mib, cancel)
                for _ in range(streams)]
        samples = [job.result() for job in jobs]
    checkpoint(cancel)
    elapsed = max(s[2] for s in samples) - min(s[1] for s in samples)
    return sum(s[0] for s in samples) * 8 / elapsed / 1e6


def run_speed_test(progress=lambda _: None, chosen=None, cancel=None):
    checkpoint(cancel)
    if chosen is None:
        progress("Finding available servers...")
        server, latency = select_server(progress, cancel)
    else:
        server = chosen
        latency = probe(server, report_error=True, cancel=cancel)
        checkpoint(cancel)
        if not isinstance(latency, (float, int)):
            raise OSError(f"Selected server unavailable. {latency or 'Unexpected HTTP response.'}")
    label = f"{server[0]} | HTTP latency: {latency:.1f} ms"
    results, errors = {}, []
    for direction, size in (("download", ROUND_DOWNLOAD_MIB), ("upload", ROUND_UPLOAD_MIB)):
        samples = []
        for i in range(ROUNDS):
            checkpoint(cancel)
            progress(f"{label} | {direction.title()} {i+1}/{ROUNDS}")
            try:
                samples.append(measure(server, direction, STREAMS, size, cancel))
            except CancelledError:
                raise
            except Exception as error:
                checkpoint(cancel)
                log_error()
                errors.append(f"{direction.title()} round {i+1}: {error}")
        results[direction] = median(samples) if len(samples) >= 2 else None
        if len(samples) >= 2:
            errors.append(f"{direction.title()} range: {min(samples):.0f}-{max(samples):.0f} Mbps ({len(samples)}/{ROUNDS} samples)")
    checkpoint(cancel)
    return results, errors, label, server
