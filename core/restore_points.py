import base64
import json
import subprocess

from core.system_info import run_powershell


def read_restore_points():
    command = """
    $ErrorActionPreference = 'Stop'
    $rows = @(Get-ComputerRestorePoint | ForEach-Object {
        [PSCustomObject]@{
            Sequence = $_.SequenceNumber
            Description = $_.Description
            Date = ([System.Management.ManagementDateTimeConverter]::ToDateTime($_.CreationTime)).ToString('yyyy-MM-dd HH:mm:ss')
            Type = $_.RestorePointType
        }
    })
    ConvertTo-Json -InputObject $rows -Compress
    """
    try:
        rows = json.loads(run_powershell(command, timeout=25))
    except subprocess.CalledProcessError as error:
        details = (error.stderr or error.stdout or "").strip()
        lines = [line.strip() for line in details.splitlines() if line.strip()]
        message = lines[0][:300] if lines else "Windows refused the restore point query."
        raise RuntimeError(message) from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Windows restore point query timed out.") from None
    if not isinstance(rows, list):
        raise ValueError("Unexpected Windows response.")
    return sorted(rows, key=lambda r:int(r["Sequence"]), reverse=True)


def create_restore_point(description):
    import uuid
    description = description.strip()
    if not description or len(description) > 60 or any(ord(c) < 32 for c in description):
        raise ValueError("Enter a description of 1 to 60 characters.")
    label = "PC Optimizer - " + description + " [" + uuid.uuid4().hex[:12] + "]"
    before = {r["Sequence"] for r in read_restore_points()}
    encoded = base64.b64encode(label.encode("utf-8")).decode("ascii")
    command = ("$ErrorActionPreference='Stop'; "
               "$description=[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String('" + encoded + "')); "
               "Checkpoint-Computer -Description $description -RestorePointType MODIFY_SETTINGS")
    try:
        run_powershell(command, timeout=180)
    except subprocess.CalledProcessError as error:
        raise RuntimeError((error.stderr or "Windows rejected creation.").strip()[:300]) from None
    except subprocess.TimeoutExpired:
        raise RuntimeError("Creation timed out. Refresh before retrying.") from None
    rows = read_restore_points()
    if not any(r["Sequence"] not in before and r["Description"] == label for r in rows):
        raise RuntimeError("No new point verified. Windows may limit creation to one point per day.")
    return rows
