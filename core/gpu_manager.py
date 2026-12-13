from subprocess import SubprocessError

from core.error_log import log_error
from core.dxgi_monitor import get_dxgi_adapters
from core.gpu_monitor import get_nvidia_sensors
from core.gpu_sensors import get_windows_gpu_sensors
from core.windows_gpu_monitor import get_windows_gpu_snapshot


def get_universal_gpu_metrics(snapshot=None):

    adapters = get_dxgi_adapters()

    if snapshot is None:
        try:
            snapshot = get_windows_gpu_snapshot()
        except (OSError, ValueError, SubprocessError):
            snapshot = {"metrics": [], "memory": {}}

    metrics = snapshot["metrics"]
    memory = snapshot["memory"]

    usage_by_luid = {}

    for metric in metrics:

        luid = metric["adapter_id"].split("_phys_")[0]

        usage = metric["usage"]

        usage_by_luid[luid] = max(
            usage_by_luid.get(luid, 0.0),
            usage
        )

    graphics_cards = []

    for adapter in adapters:

        # Ignore software rendering adapters
        if adapter["software_adapter"]:
            continue

        luid = adapter["luid"]
        gpu_memory = memory.get(luid, {})

        graphics_cards.append({
            "id": luid,
            "name": adapter["name"],
            "manufacturer": adapter["manufacturer"],
            "usage": usage_by_luid.get(luid),
            "vram_total": (
                adapter["dedicated_memory"] / (1024 ** 2)
            ),
            "shared_memory": (
                adapter["shared_memory"] / (1024 ** 2)
            ),
            "vram_used": gpu_memory.get("vram_used"),
            "shared_used": gpu_memory.get("shared_used"),
            "temperature": None,
            "power": None
        })

    nvidia_devices = []

    if any(
        gpu["manufacturer"] == "NVIDIA"
        for gpu in graphics_cards
    ):

        try:
            nvidia_devices = get_nvidia_sensors()

        except Exception:
            log_error()
            nvidia_devices = []

    def measured(card):
        return any(card[key] is not None for key in ("usage", "vram_used", "shared_used"))

    # Keep distinct adapters unless NVML reports one matching NVIDIA device
    # and Windows has exactly one measured adapter for that model.
    visible = []
    for gpu in graphics_cards:
        if gpu["manufacturer"] == "NVIDIA":
            name = gpu["name"].casefold()
            matches = [d for d in nvidia_devices if d["name"].casefold() == name]
            peers = [g for g in graphics_cards if g["manufacturer"] == "NVIDIA"
                     and g["name"].casefold() == name]
            active = [g for g in peers if measured(g)]
            if len(matches) == 1 and len(active) <= 1:
                if len(peers) > 1 and not active:
                    if gpu is not peers[0]:
                        continue
                    # Represent the single NVML device without guessing its Windows LUID.
                    gpu["id"] = "nvml:" + name
                    gpu["vram_total"] = matches[0].get("vram_total")
                    gpu["shared_memory"] = None
                if len(peers) > 1 and active and not measured(gpu):
                    continue
                for key in ("usage", "vram_used"):
                    if gpu[key] is None:
                        gpu[key] = matches[0].get(key)
                gpu["temperature"] = matches[0].get("temperature")
                gpu["power"] = matches[0].get("power")

        if gpu["temperature"] is None and not gpu["id"].startswith("nvml:"):
            try:
                gpu["temperature"] = get_windows_gpu_sensors(gpu["id"]).get("temperature")
            except (OSError, ValueError):
                pass
        visible.append(gpu)

    return visible
