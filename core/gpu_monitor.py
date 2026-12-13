try:
    import pynvml
except (ImportError, OSError):
    pynvml = None
import json
from core.system_info import run_powershell


def get_gpu_specs(index=0):
    if pynvml is None:
        raise RuntimeError("NVIDIA monitoring unavailable.")

    pynvml.nvmlInit()

    try:
        handle = pynvml.nvmlDeviceGetHandleByIndex(index)

        architectures = {
            2: "Kepler",
            3: "Maxwell",
            4: "Pascal",
            5: "Volta",
            6: "Turing",
            7: "Ampere",
            8: "Ada Lovelace",
            9: "Hopper",
            10: "Blackwell",
            13: "Rubin"
        }

        name = pynvml.nvmlDeviceGetName(handle)

        architecture = pynvml.nvmlDeviceGetArchitecture(handle)

        cores = pynvml.nvmlDeviceGetNumGpuCores(handle)

        memory = pynvml.nvmlDeviceGetMemoryInfo(handle)

        bus_width = pynvml.nvmlDeviceGetMemoryBusWidth(handle)

        pcie_gen = pynvml.nvmlDeviceGetMaxPcieLinkGeneration(handle)
        pcie_width = pynvml.nvmlDeviceGetMaxPcieLinkWidth(handle)

        driver = pynvml.nvmlSystemGetDriverVersion()
        vbios = pynvml.nvmlDeviceGetVbiosVersion(handle)

        return {
            "Graphics Card": name,
            "GPU Manufacturer": "NVIDIA",
            "Architecture": architectures.get(architecture, "Unknown"),
            "CUDA Cores": cores,
            "Total VRAM": f"{memory.total / (1024 ** 3):.1f} GB",
            "Memory Bus Width": f"{bus_width}-bit",
            "Maximum PCIe Link": f"PCIe {pcie_gen}.0 x{pcie_width}",
            "Driver Version": driver,
            "VBIOS Version": vbios
        }

    finally:
        pynvml.nvmlShutdown()


def get_all_gpu_specs():

    command = r"""
    Get-CimInstance Win32_VideoController |
    Where-Object { $_.PNPDeviceID -like 'PCI\*' } |
    Select-Object Name, DriverVersion,
    AdapterCompatibility, PNPDeviceID |
    ConvertTo-Json
    """

    result = run_powershell(command)

    adapters = json.loads(result or "[]")

    if isinstance(adapters, dict):
        adapters = [adapters]

    adapters = adapters or []

    modules = []

    manufacturers = {
        "VEN_10DE": "NVIDIA",
        "VEN_1002": "AMD",
        "VEN_8086": "Intel"
    }

    for adapter in adapters:

        device_id = (
            adapter.get("PNPDeviceID") or ""
        ).upper()

        manufacturer = next(
            (
                name
                for code, name in manufacturers.items()
                if code in device_id
            ),
            adapter.get("AdapterCompatibility")
            or "Unknown"
        )

        modules.append({
            "Graphics Card": adapter.get("Name") or "Unknown",
            "GPU Manufacturer": manufacturer,
            "Driver Version": (
                adapter.get("DriverVersion") or "Unavailable"
            )
        })

    if pynvml is None or not any(m["GPU Manufacturer"] == "NVIDIA" for m in modules):
        return {"total": 0, "count": len(modules), "modules": modules}

    # Enhance NVIDIA specifications when available
    nvidia_specs = []

    try:
        pynvml.nvmlInit()

        try:
            count = pynvml.nvmlDeviceGetCount()
        finally:
            pynvml.nvmlShutdown()

        for index in range(count):

            try:
                nvidia_specs.append(get_gpu_specs(index))
            except pynvml.NVMLError:
                continue

    except pynvml.NVMLError:
        pass

    for module in modules:

        if module["GPU Manufacturer"] != "NVIDIA":
            continue

        name = module["Graphics Card"].casefold()

        matches = [
            specs for specs in nvidia_specs
            if specs["Graphics Card"].casefold() == name
        ]

        same_name = [
            item for item in modules
            if item["Graphics Card"].casefold() == name
        ]

        if len(matches) == 1 and len(same_name) == 1:
            module.update(matches[0])

    return {
        "total": 0,
        "count": len(modules),
        "modules": modules
    }


def get_nvidia_sensors():

    devices = []
    if pynvml is None:
        return devices

    try:
        pynvml.nvmlInit()

    except pynvml.NVMLError:
        return devices

    try:

        count = pynvml.nvmlDeviceGetCount()

        for index in range(count):

            try:
                handle = pynvml.nvmlDeviceGetHandleByIndex(index)
                name = pynvml.nvmlDeviceGetName(handle)

            except pynvml.NVMLError:
                continue

            temperature = None
            power = None

            try:
                temperature = pynvml.nvmlDeviceGetTemperature(
                    handle,
                    pynvml.NVML_TEMPERATURE_GPU
                )

            except pynvml.NVMLError:
                pass

            try:
                power = round(
                    pynvml.nvmlDeviceGetPowerUsage(handle) / 1000,
                    2
                )

            except pynvml.NVMLError:
                pass

            usage = used = total = None
            try:
                usage = float(pynvml.nvmlDeviceGetUtilizationRates(handle).gpu)
            except pynvml.NVMLError:
                pass
            try:
                memory = pynvml.nvmlDeviceGetMemoryInfo(handle)
                used = memory.used / (1024 ** 2)
                total = memory.total / (1024 ** 2)
            except pynvml.NVMLError:
                pass
            devices.append({
                "usage": usage,
                "vram_used": used,
                "vram_total": total,
                "name": name,
                "temperature": temperature,
                "power": power
            })

    finally:
        pynvml.nvmlShutdown()

    return devices
