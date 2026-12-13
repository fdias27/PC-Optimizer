from pathlib import Path

from PySide6.QtGui import QIcon


def package_icon(entry):
    root = entry.get("package_root")
    logo = entry.get("package_logo")
    if not root or not logo:
        return QIcon()

    base = Path(root) / logo
    try:
        if base.is_file():
            return QIcon(str(base))
        # MSIX packages often store only qualified image variants.
        candidates = list(base.parent.glob(f"{base.stem}.targetsize-64*{base.suffix}"))
        candidates += list(base.parent.glob(f"{base.stem}.scale-200*{base.suffix}"))
        candidates += list(base.parent.glob(f"{base.stem}.*{base.suffix}"))
        for candidate in candidates:
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    except OSError:
        pass
    return QIcon()
