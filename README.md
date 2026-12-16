# PC Optimizer

Windows desktop app built with Python and PySide6. It provides system monitoring, a process table, a game library, startup management, network diagnostics and a disk cleanup review.

![System Overview showing CPU, memory, GPU, and disk usage](assets/system-overview.png)

## Disk cleanup

![Cleaner showing cleanup categories and selected space before deletion](assets/cleaner.png)

## Run from source

Use 64-bit Python on Windows. The current development environment uses Python 3.15.

~~~powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
.\venv\Scripts\python.exe main.py
~~~

Optional NVIDIA support uses requirements-nvidia.txt. CPU temperature and package power use the optional CpuReader Windows service, installed by setup with administrator approval. Unsupported sensors may show N/A.

## Tests

~~~powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\venv\Scripts\python.exe -m unittest discover -s tests
~~~

## Offline installer

The installer build uses PyInstaller, Inno Setup 7 and the Windows .NET Framework compiler. Before running telemetry/build.ps1, place the pinned LibreHardwareMonitor archive and PawnIO installer in telemetry/vendor. The build verifies SHA-256 digests in telemetry/stage.py. See [third-party sources and notices](telemetry/notices/Sources.txt). Vendor binaries are supplied separately.

See [CHANGELOG.md](CHANGELOG.md) for recent changes.

