import psutil

RESOURCE_LIMITS = (70, 85)
STORAGE_LIMITS = (80, 90)


def analyze(cpu, memory, disks):
    findings = []
    if cpu >= RESOURCE_LIMITS[1]:
        findings.append(("High CPU activity", "Review CPU-intensive processes in Processes. A short peak is normal."))
    elif cpu >= RESOURCE_LIMITS[0]:
        findings.append(("Elevated CPU activity", "Monitor CPU activity in Processes if it remains elevated."))
    if memory >= RESOURCE_LIMITS[1]:
        findings.append(("High memory usage", "Review applications using memory. Close unused apps after saving work."))
    elif memory >= RESOURCE_LIMITS[0]:
        findings.append(("Elevated memory usage", "Review memory-intensive applications if usage continues to rise."))
    for drive, percent in disks:
        if percent >= STORAGE_LIMITS[1]:
            findings.append((f"Low free space on {drive}", "Review cleanup candidates in Cleaner."))
        elif percent >= STORAGE_LIMITS[0]:
            findings.append((f"Storage warning on {drive}", "Review available space. Cleaner can identify supported cleanup candidates on your PC."))
    findings.sort(key=lambda row: not row[0].startswith(("High ", "Low free space")))
    return findings


def sample_resources():
    cpu = psutil.cpu_percent(interval=1.0)
    memory = psutil.virtual_memory().percent
    disks = []
    skipped = 0
    for partition in psutil.disk_partitions():
        if "fixed" not in partition.opts.split(","):
            continue
        try:
            disks.append((partition.mountpoint, psutil.disk_usage(partition.mountpoint).percent))
        except OSError:
            skipped += 1
    return {"cpu": cpu, "memory": memory, "disks": disks,
            "skipped": skipped, "findings": analyze(cpu, memory, disks)}
