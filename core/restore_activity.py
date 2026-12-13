from datetime import datetime

from core.error_log import log_error
from core.cleanup_history import get_cleanup_history
from core.performance_manager import power_history
from core.service_manager import service_history
from core.startup_history import get_startup_history


def read_activity():
    sources = (
        ("Power", power_history, lambda r:(r["stamp"], r["action"], f'{r["old_name"]} → {r["new_name"]}')),
        ("Startup", get_startup_history, lambda r:(r["created_at"], r["display_name"], f'{r["previous_status"]} → {r["new_status"]}')),
        ("Services", service_history, lambda r:(r["stamp"], r["name"], f'{r["previous"]} → {r["target"]} | {r["outcome"]}')),
        ("Cleaner", get_cleanup_history, lambda r:(r["created_at"], "Cleanup", f'{r["processed"]} processed | {r["skipped"]} skipped')),
    )
    rows, warnings = [], []
    for category, loader, convert in sources:
        try:
            for record in loader()[:100]:
                try:
                    stamp, action, detail = convert(record)
                    dt = datetime.fromisoformat(stamp).astimezone()
                    rows.append((dt, category, action, detail))
                except (ValueError, TypeError, KeyError):
                    warnings.append(category + ": invalid record")
        except Exception as error:
            log_error()
            warnings.append(category + ": " + str(error))
    rows.sort(key=lambda r:r[0], reverse=True)
    return rows, warnings
