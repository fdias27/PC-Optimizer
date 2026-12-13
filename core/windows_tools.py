"""Resolve Windows utilities independently of the working directory."""
from pathlib import Path
from win32api import GetSystemDirectory

SYSTEM = Path(GetSystemDirectory())
POWERSHELL = str(SYSTEM / "WindowsPowerShell" / "v1.0" / "powershell.exe")
