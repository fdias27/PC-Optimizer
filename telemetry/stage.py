from pathlib import Path
import hashlib
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parent
VENDOR = ROOT / 'vendor'
PAYLOAD = ROOT / 'payload'
ARCHIVE = 'LibreHardwareMonitor.zip'
DRIVER = 'PawnIO_setup.exe'
# SHA-256 from the Microsoft winget-pkgs manifests for these exact releases.
DIGESTS = {
    ARCHIVE: '086D9F1B5A99E643EDC2CFAAAC16051685B551E4C5AC0B32A57C58C0E529C001',
    DRIVER: '1F519A22E47187F70A1379A48CA604981C4FCF694F4E65B734AAA74A9FBA3032',
}


def verify(directory):
    for name, digest in DIGESTS.items():
        if hashlib.sha256((directory / name).read_bytes()).hexdigest().upper() != digest:
            raise ValueError(f'Unexpected file or corrupt archive: {name}')


def stage():
    verify(VENDOR)
    PAYLOAD.mkdir(exist_ok=True)
    with ZipFile(VENDOR / ARCHIVE) as archive:
        # .NET Framework assembly closure of LibreHardwareMonitorLib 0.9.6.
        for name in ('LibreHardwareMonitorLib', 'System.Memory', 'System.Numerics.Vectors',
                     'System.Runtime.CompilerServices.Unsafe', 'System.Buffers',
                     'RAMSPDToolkit-NDD', 'BlackSharp.Core', 'HidSharp', 'DiskInfoToolkit'):
            filename = name + '.dll'
            (PAYLOAD / filename).write_bytes(archive.read(filename))
        config = archive.read('LibreHardwareMonitor.exe.config')
        (PAYLOAD / 'CpuReader.exe.config').write_bytes(config)


if __name__ == '__main__':
    stage()
