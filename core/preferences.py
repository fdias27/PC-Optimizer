from PySide6.QtCore import QSettings

PAGES = ("Overview", "Hardware", "Processes", "Cleaner", "Performance", "Gaming", "Startup", "Network", "Restore", "Settings")


def storage():
    return QSettings(QSettings.Format.IniFormat, QSettings.Scope.UserScope, "PCOptimizer", "Preferences")


def startup_page():
    value = storage().value("general/startup_page", "Overview")
    return value if value in PAGES else "Overview"


def remember_window():
    return storage().value("general/remember_window", True, type=bool)


def save_preferences(page, remember):
    if page not in PAGES:
        raise ValueError("Invalid startup page.")
    settings = storage()
    settings.setValue("general/startup_page", page)
    settings.setValue("general/remember_window", bool(remember))
    if not remember:
        settings.remove("window/geometry")
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("Unable to save preferences.")


def restore_window(window):
    if remember_window():
        from PySide6.QtCore import QByteArray
        geometry = storage().value("window/geometry")
        if isinstance(geometry, QByteArray) and not geometry.isEmpty():
            window.restoreGeometry(geometry)


def save_window(window):
    if remember_window():
        settings = storage()
        settings.setValue("window/geometry", window.saveGeometry())
        settings.sync()

PROFILES = {"Standard": (1000, 3000, 1000), "Balanced": (2000, 5000, 2000), "Low resource": (5000, 10000, 5000)}


def cpu_monitoring():
    return storage().value("general/cpu_monitoring", True, type=bool)


def monitoring_profile():
    value = storage().value("general/monitoring_profile", "Standard")
    return value if value in PROFILES else "Standard"


def monitoring_interval(module):
    return PROFILES[monitoring_profile()][{"overview":0, "processes":1, "network":2}[module]]


def save_monitoring_profile(value, cpu_enabled=None):
    if value not in PROFILES:
        raise ValueError("Invalid monitoring profile.")
    settings = storage()
    settings.setValue("general/monitoring_profile", value)
    if cpu_enabled is not None:
        settings.setValue("general/cpu_monitoring", cpu_enabled)
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        raise OSError("Unable to save monitoring preferences.")
