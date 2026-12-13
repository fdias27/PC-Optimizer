from core.pdh_monitor import PDHMonitor
from core.windows_gpu_monitor import get_windows_gpu_memory, get_windows_gpu_metrics


class PDHGPUMonitor:

    def __init__(self):

        self.monitor = PDHMonitor()

        try:

            self.monitor.add_counter(
                "usage",
                r"\GPU Engine(*)\Utilization Percentage"
            )

            # Optional memory counters should not disable live engine usage.
            for key, path in (
                ("dedicated", r"\GPU Adapter Memory(*)\Dedicated Usage"),
                ("shared", r"\GPU Adapter Memory(*)\Shared Usage"),
            ):
                try:
                    self.monitor.add_counter(key, path)
                except OSError:
                    continue

            self.monitor.collect()

        except Exception:

            self.monitor.close()
            raise

    def read_memory(self, key):
        if key not in self.monitor.counters:
            return []
        try:
            return self.monitor.read_counter(key)
        except OSError:
            # Retry on the next sample. Never substitute zero for missing data.
            return []

    def get_snapshot(self):

        self.monitor.collect()

        usage = self.monitor.read_counter("usage")
        dedicated = self.read_memory("dedicated")
        shared = self.read_memory("shared")

        engine_counters = [
            {
                "Name": item["name"],
                "UtilizationPercentage": item["value"]
            }
            for item in usage
        ]

        memory_counters = {}

        for item in dedicated:

            name = item["name"]

            memory_counters[name] = {
                "Name": name,
                "DedicatedUsage": item["value"]
            }

        for item in shared:

            name = item["name"]

            if name not in memory_counters:

                memory_counters[name] = {
                    "Name": name
                }

            memory_counters[name]["SharedUsage"] = (
                item["value"]
            )

        return {
            "metrics": get_windows_gpu_metrics(
                engine_counters
            ),
            "memory": get_windows_gpu_memory(
                list(memory_counters.values())
            )
        }

    def close(self):

        self.monitor.close()
