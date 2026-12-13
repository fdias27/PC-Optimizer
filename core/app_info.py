import ctypes
from ctypes import wintypes
from functools import lru_cache

version = ctypes.WinDLL("version", use_last_error=True)

version.GetFileVersionInfoSizeW.argtypes = [
    wintypes.LPCWSTR,
    ctypes.POINTER(wintypes.DWORD)
]

version.GetFileVersionInfoSizeW.restype = wintypes.DWORD

version.GetFileVersionInfoW.argtypes = [
    wintypes.LPCWSTR,
    wintypes.DWORD,
    wintypes.DWORD,
    wintypes.LPVOID
]

version.GetFileVersionInfoW.restype = wintypes.BOOL

version.VerQueryValueW.argtypes = [
    wintypes.LPCVOID,
    wintypes.LPCWSTR,
    ctypes.POINTER(ctypes.c_void_p),
    ctypes.POINTER(wintypes.UINT)
]

version.VerQueryValueW.restype = wintypes.BOOL


@lru_cache(maxsize=512)
def get_app_description(
    path,
    fields=("FileDescription", "ProductName")
):

    if not path:
        return None

    size = version.GetFileVersionInfoSizeW(path, None)

    if not size:
        return None

    buffer = ctypes.create_string_buffer(size)

    if not version.GetFileVersionInfoW(
        path, 0, size, buffer
    ):
        return None

    pointer = ctypes.c_void_p()
    length = wintypes.UINT()

    translations = []

    if version.VerQueryValueW(
        buffer,
        r"\VarFileInfo\Translation",
        ctypes.byref(pointer),
        ctypes.byref(length)
    ):

        words = ctypes.cast(
            pointer,
            ctypes.POINTER(wintypes.WORD)
        )

        for i in range(0, length.value // 2 - 1, 2):

            translations.append(
                f"{words[i]:04x}{words[i + 1]:04x}"
            )

    for language in translations + ["040904b0", "040904e4"]:

        for field in fields:

            query = fr"\StringFileInfo\{language}\{field}"

            if version.VerQueryValueW(
                buffer,
                query,
                ctypes.byref(pointer),
                ctypes.byref(length)
            ) and pointer.value and length.value:

                description = ctypes.wstring_at(
                    pointer, length.value
                ).rstrip("\0").strip()

                if description:
                    return description

    return None

WINDOWS_PROCESS_NAMES = {
    "system": "System",
    "registry": "Registry",
    "svchost.exe": "Service Host",
    "dwm.exe": "Desktop Window Manager",
    "explorer.exe": "Windows Explorer",
    "csrss.exe": "Client Server Runtime Process",
    "wininit.exe": "Windows Start-Up Application",
    "winlogon.exe": "Windows Logon Application",
    "services.exe": "Services and Controller App",
    "lsass.exe": "Local Security Authority Process",
    "smss.exe": "Windows Session Manager",
    "memcompression": "Memory Compression",
    "taskhostw.exe": "Host Process for Windows Tasks",
    "runtimebroker.exe": "Runtime Broker",
    "sihost.exe": "Shell Infrastructure Host",
    "conhost.exe": "Console Window Host",
    "searchhost.exe": "Windows Search",
    "searchindexer.exe": "Windows Search Indexer",
    "startmenuexperiencehost.exe": "Start Menu",
    "shellexperiencehost.exe": "Windows Shell Experience Host",
    "securityhealthservice.exe": "Windows Security Service",
    "securityhealthsystray.exe": "Windows Security Notification",
    "msmpeng.exe": "Antimalware Service Executable",
    "audiodg.exe": "Windows Audio Device Graph Isolation",
    "spoolsv.exe": "Print Spooler",
    "ctfmon.exe": "CTF Loader",
    "fontdrvhost.exe": "Usermode Font Driver Host",
    "taskmgr.exe": "Task Manager",
    "dllhost.exe": "COM Surrogate",
    "wmiprvse.exe": "WMI Provider Host",
    "textinputhost.exe": "Windows Input Experience",
    "applicationframehost.exe": "Application Frame Host"
}


def get_display_name(name, path):

    normalized_name = name.lower()

    if normalized_name in WINDOWS_PROCESS_NAMES:
        return WINDOWS_PROCESS_NAMES[normalized_name]

    description = get_app_description(path)

    if description:
        return description

    return name

APPLICATION_FAMILIES = {
    "leagueclient.exe": "League of Legends",
    "leagueclientux.exe": "League of Legends",
    "leagueclientuxrender.exe": "League of Legends",
    "league of legends.exe": "League of Legends",

    "steam.exe": "Steam",
    "steamwebhelper.exe": "Steam",

    "discord.exe": "Discord",

    "spotify.exe": "Spotify",

    "epicgameslauncher.exe": "Epic Games Launcher",
    "epicwebhelper.exe": "Epic Games Launcher",

    "riotclientservices.exe": "Riot Client",
    "riotclientux.exe": "Riot Client",
    "riotclientuxrender.exe": "Riot Client"
}


def get_application_family(name, path):

    if not path:
        return None

    normalized_name = name.lower()

    return APPLICATION_FAMILIES.get(normalized_name)
