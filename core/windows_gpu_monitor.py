import json
import re
from collections import defaultdict

from core.system_info import run_powershell


def get_windows_gpu_metrics(counters=None):

    if counters is None:

        command = """
        Get-CimInstance `
            -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine `
            -ErrorAction Stop |
        Select-Object Name, UtilizationPercentage |
        ConvertTo-Json
        """

        result = run_powershell(command)

        counters = json.loads(result or "[]")

    if isinstance(counters, dict):
        counters = [counters]

    counters = counters or []

    engines = defaultdict(float)

    pattern = re.compile(
        r"luid_(0x[0-9a-f]+_0x[0-9a-f]+)"
        r"_phys_(\d+)_eng_(\d+)",
        re.IGNORECASE
    )

    for counter in counters:

        name = counter.get("Name") or ""
        match = pattern.search(name)

        usage = counter.get("UtilizationPercentage")

        if not match or usage is None:
            continue

        luid, physical, engine = match.groups()

        key = (
            luid.lower(),
            physical,
            engine
        )

        engines[key] += float(usage)

    adapters = defaultdict(list)

    for key, usage in engines.items():

        luid, physical, engine = key

        adapter_key = f"{luid}_phys_{physical}"

        adapters[adapter_key].append(
            max(0.0, min(100.0, usage))
        )

    return [
        {
            "adapter_id": adapter_id,
            "usage": round(max(values), 1)
        }
        for adapter_id, values in adapters.items()
    ]


def get_windows_gpu_memory(counters=None):

    if counters is None:

        command = """
        Get-CimInstance `
            -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory `
            -ErrorAction Stop |
        Select-Object Name, DedicatedUsage, SharedUsage |
        ConvertTo-Json
        """

        result = run_powershell(command)

        counters = json.loads(result or "[]")

    if isinstance(counters, dict):
        counters = [counters]

    counters = counters or []

    memory = {}

    pattern = re.compile(
        r"luid_(0x[0-9a-f]+_0x[0-9a-f]+)",
        re.IGNORECASE
    )

    for counter in counters:

        name = counter.get("Name") or ""

        match = pattern.search(name)

        if not match:
            continue

        luid = match.group(1).lower()

        dedicated = counter.get("DedicatedUsage")
        shared = counter.get("SharedUsage")

        if luid not in memory:

            memory[luid] = {
                "vram_used": None,
                "shared_used": None
            }

        if dedicated is not None:
            memory[luid]["vram_used"] = (
                (memory[luid]["vram_used"] or 0)
                + int(dedicated) / (1024 ** 2)
            )

        if shared is not None:
            memory[luid]["shared_used"] = (
                (memory[luid]["shared_used"] or 0)
                + int(shared) / (1024 ** 2)
            )

    return memory


def get_windows_gpu_snapshot():

    command = """
    $engines = @()
    $memory = @()

    try {
        $engines = @(
            Get-CimInstance `
                -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine `
                -ErrorAction Stop |
            Select-Object Name, UtilizationPercentage
        )
    }
    catch {}

    try {
        $memory = @(
            Get-CimInstance `
                -ClassName Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory `
                -ErrorAction Stop |
            Select-Object Name, DedicatedUsage, SharedUsage
        )
    }
    catch {}

    [PSCustomObject]@{
        Engines = $engines
        Memory = $memory
    } | ConvertTo-Json -Depth 4
    """

    result = run_powershell(command)

    snapshot = json.loads(result or "{}")

    return {
        "metrics": get_windows_gpu_metrics(
            snapshot.get("Engines") or []
        ),
        "memory": get_windows_gpu_memory(
            snapshot.get("Memory") or []
        )
    }
