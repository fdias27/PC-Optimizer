import json
import os
import re
import winreg
from pathlib import Path


def read_vdf(path):
    source = path.read_text(encoding="utf-8-sig")
    tokens = iter(re.findall(r'"(?:\\.|[^"\\])*"|[{}]', source))

    def parse(nested=False):
        result = {}
        for key in tokens:
            if key == "}":
                if nested:
                    return result
                raise ValueError("Unexpected closing brace")
            value = next(tokens, None)
            if not key.startswith('"') or value is None:
                raise ValueError("Invalid manifest")
            key = decode(key)
            result[key] = parse(True) if value == "{" else decode(value)
        if nested:
            raise ValueError("Incomplete manifest")
        return result

    def decode(token):
        if not token.startswith('"'):
            raise ValueError("Invalid manifest value")
        return token[1:-1].replace('\\\\', '\\').replace('\\"', '"')

    return parse()


def steam_roots():
    for hive, key, value in [
        (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
    ]:
        try:
            with winreg.OpenKey(hive, key) as handle:
                path, _ = winreg.QueryValueEx(handle, value)
                if path:
                    yield Path(path)
        except OSError:
            pass
    if os.environ.get("ProgramFiles(x86)"):
        yield Path(os.environ["ProgramFiles(x86)"]) / "Steam"


def steam_artwork(caches, appid):
    for cache in caches:
        folder = cache / appid
        if folder.is_dir():
            for image in folder.glob("*.jpg"):
                if re.fullmatch(r"[a-fA-F0-9]{40}", image.stem) and image.is_file():
                    return str(image)
        for image in (folder / "header.jpg", folder / "library_header.jpg",
                      cache / (appid + "_header.jpg"), folder / "library_600x900.jpg"):
            if image.is_file():
                return str(image)
    return None


def scan_steam(roots, errors):
    roots = list(roots)
    caches = [root / "appcache" / "librarycache" for root in roots]
    libraries = set()
    for root in roots:
        if not root.is_dir():
            continue
        libraries.add(root)
        file = root / "steamapps" / "libraryfolders.vdf"
        if file.is_file():
            try:
                for key, item in read_vdf(file).get("libraryfolders", {}).items():
                    if key.isdigit():
                        libraries.add(Path(item["path"] if isinstance(item, dict) else item))
            except (OSError, ValueError, KeyError, TypeError) as error:
                errors.append(f"Steam libraries: {error}")
    for root in libraries:
        try:
            manifests = list((root / "steamapps").glob("appmanifest_*.acf"))
        except OSError as error:
            errors.append(str(error))
            continue
        for file in manifests:
            try:
                info = read_vdf(file)["AppState"]
                folder = root / "steamapps" / "common" / info["installdir"]
                if folder.parent != root / "steamapps" / "common" or not folder.is_dir():
                    continue
                if int(info.get("StateFlags", "0")) & 4:
                    appid = info["appid"]
                    if not appid.isdigit():
                        continue
                    artwork = steam_artwork(caches, appid)
                    yield dict(id="steam:" + appid, name=info["name"], launcher="Steam", path=str(folder),
                               artwork=artwork, auxiliary=appid == "228980")
            except (OSError, ValueError, KeyError, TypeError) as error:
                errors.append(f"{file.name}: {error}")


def scan_epic(directory, errors):
    for file in directory.glob("*.item"):
        try:
            info = json.loads(file.read_text(encoding="utf-8-sig"))
            folder = Path(info["InstallLocation"])
            if info.get("bIsIncompleteInstall") or not folder.is_absolute() or not folder.is_dir():
                continue
            if not info.get("LaunchExecutable"):
                continue
            yield dict(id="epic:" + info["AppName"], name=info["DisplayName"], launcher="Epic Games", path=str(folder))
        except (OSError, ValueError, KeyError, TypeError) as error:
            errors.append(f"{file.name}: {error}")


def scan_riot(directory, errors):
    # Riot client configuration alone does not establish installed games.
    file = directory / "RiotClientInstalls.json"
    if not file.is_file():
        return
    try:
        data = json.loads(file.read_text(encoding="utf-8-sig"))
        known = {"valorant": ("VALORANT", "live/VALORANT.exe"), "league of legends": ("League of Legends", "LeagueClient.exe"), "legends of runeterra": ("Legends of Runeterra", "live/LoR.exe")}
        for path in data.get("associated_client", {}):
            folder = Path(path)
            match = known.get(folder.name.casefold())
            if match and (folder / match[1]).is_file():
                name = match[0]
                yield dict(id="riot:" + name.casefold(), name=name, launcher="Riot Games", path=str(folder),
                           icon_path=str(folder / match[1]))
    except (OSError, ValueError, TypeError, AttributeError) as error:
        errors.append(f"Riot: {error}")


def registry_rows(hive, path, view, errors):
    try:
        with winreg.OpenKey(hive, path, 0, winreg.KEY_READ | view) as root:
            count = winreg.QueryInfoKey(root)[0]
            for i in range(count):
                try:
                    name = winreg.EnumKey(root, i)
                    with winreg.OpenKey(root, name) as key:
                        values = {}
                        for j in range(winreg.QueryInfoKey(key)[1]):
                            field, value, _ = winreg.EnumValue(key, j)
                            values[field.casefold()] = value
                    yield name, values
                except OSError:
                    continue
    except FileNotFoundError:
        return
    except OSError as error:
        errors.append(f"Registry {path}: {error}")


def installation_folder(value):
    if not isinstance(value, str) or not value.strip():
        return None
    path = Path(os.path.expandvars(value.strip().strip('"')))
    return path if path.is_absolute() and path.is_dir() else None


def registry_game(key, values):
    name = values.get("displayname")
    if not isinstance(name, str) or not name.strip():
        return None
    if values.get("systemcomponent") == 1 or values.get("parentkeyname") or values.get("releasetype"):
        return None
    lower = name.casefold().strip()
    if lower in {"ea app", "ea desktop", "origin", "ubisoft connect", "uplay",
                 "battle.net", "battle.net app", "blizzard app", "gog galaxy", "galaxy client"}:
        return None
    if any(word in lower for word in ("redistributable", "runtime", "anti-cheat", "anticheat", "sdk", "launcher", "updater", "helper")):
        return None
    uninstall = str(values.get("uninstallstring", "")).casefold()
    publisher = str(values.get("publisher", "")).casefold()
    # Publisher alone is insufficient: the same title may be installed via Steam.
    if "ubisoft" in publisher and ("uplay://" in uninstall or "ubisoft game launcher" in uninstall):
        source = "Ubisoft Connect"
    elif ("electronic arts" in publisher or publisher == "ea") and any(x in uninstall for x in ("origin://", "origin games", "ea desktop", "eadesktop", "eainstaller")):
        source = "EA App / Origin"
    elif ("blizzard" in publisher or "activision" in publisher) and any(x in uninstall for x in ("battle.net", "battle net", "blizzard uninstall")):
        source = "Battle.net"
    elif ("gog.com" in publisher or "gog sp." in publisher) and re.fullmatch(r"[0-9]+_is1", key, re.I):
        source = "GOG"
    else:
        return None
    folder = installation_folder(values.get("installlocation"))
    if not folder:
        return None
    return dict(id="registry:" + source.casefold() + ":" + key.casefold(),
                name=name, launcher=source, path=str(folder))


def scan_extra_launchers(errors):
    for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            for key, values in registry_rows(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall", view, errors):
                game = registry_game(key, values)
                if game:
                    yield game
            for key, values in registry_rows(hive, r"SOFTWARE\GOG.com\Games", view, errors):
                folder = installation_folder(values.get("path"))
                name = values.get("gamename")
                if folder and isinstance(name, str) and name.strip():
                    yield dict(id="gog:" + key, name=name, launcher="GOG", path=str(folder))


def fixed_game_drives():
    import ctypes

    kernel = ctypes.windll.kernel32
    mask = kernel.GetLogicalDrives()
    for index in range(26):
        if mask & (1 << index):
            drive = chr(65 + index) + ":\\"
            if kernel.GetDriveTypeW(drive) == 3:
                yield Path(drive)


def scan_known_game_folders(drives):
    titles = (
        ("Fortnite", "FortniteGame/Binaries/Win64/FortniteClient-Win64-Shipping.exe",
         "epic:Fortnite", "Epic Games"),
        ("Grand Theft Auto V Enhanced", "GTA5_Enhanced.exe", "rockstar:gtav-enhanced", "Rockstar Games"),
        ("Grand Theft Auto V", "GTA5.exe", "rockstar:gtav", "Rockstar Games"),
        ("Grand Theft Auto V Legacy", "GTA5.exe", "rockstar:gtav", "Rockstar Games"),
    )
    for drive in drives:
        for name, executable, game_id, launcher in titles:
            vendor = "Epic Games" if launcher == "Epic Games" else "Rockstar Games"
            for base in (drive, drive / "Games", drive / vendor, drive / "Program Files" / vendor):
                folder = base / name
                binary = folder / executable
                if binary.is_file():
                    # Prefer the owning store when its metadata is available.
                    source = launcher
                    if launcher == "Rockstar Games" and (folder / ".egstore").is_dir():
                        source = "Epic Games"
                    yield dict(id=game_id, name=name, launcher=source, path=str(folder),
                               icon_path=str(binary))


def get_installed_games():
    errors = []
    games = {}
    sources = [scan_steam(steam_roots(), errors)]
    if os.environ.get("ProgramData"):
        base = Path(os.environ["ProgramData"])
        sources.extend([scan_epic(base / "Epic/EpicGamesLauncher/Data/Manifests", errors),
                        scan_riot(base / "Riot Games", errors)])
    sources.append(scan_extra_launchers(errors))
    sources.append(scan_known_game_folders(fixed_game_drives()))
    seen_paths = set()
    for source in sources:
        try:
            for game in source:
                location = os.path.normcase(os.path.normpath(game["path"]))
                if location in seen_paths or game["id"] in games:
                    continue
                seen_paths.add(location)
                games[game["id"]] = game
        except OSError as error:
            errors.append(str(error))
    return sorted(games.values(), key=lambda game: game["name"].casefold()), errors
