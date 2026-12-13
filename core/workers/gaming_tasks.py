from PySide6.QtCore import QObject, QRunnable, Signal

from core.error_log import log_error
from core.game_activity import read_activity, watch_game
from core.game_inventory import get_installed_games
from core.gaming_session import boost_game, end_session, read_watch, save_watch, start_session
from core.session_metrics import record, sample


class GamingTaskSignals(QObject):
    done = Signal(object, str)


class GameScan(QRunnable):
    def __init__(self):
        super().__init__()
        self.signals = GamingTaskSignals()

    def run(self):
        try:
            self.signals.done.emit(get_installed_games(), "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))


class ActivityTask(QRunnable):
    def __init__(self, games, generation, session=None):
        super().__init__()
        self.games = games
        self.generation = generation
        self.session = session
        self.signals = GamingTaskSignals()

    def run(self):
        try:
            result = read_activity(self.games)
            watch = None
            if self.session and self.session["outcome"] == "Active":
                sid = self.session["id"]
                exe, identities = read_watch(sid)
                if not exe:
                    game = next((g for g in self.games if g["id"] == self.session["game_id"]), {})
                    exe = game.get("executable")
                if exe:
                    live, uncertain = watch_game(exe, identities)
                    if live:
                        save_watch(sid, exe, live + uncertain)
                    watch = (sid, bool(identities or live), bool(live or uncertain))
            self.signals.done.emit((self.generation, result, watch), "")
        except Exception as error:
            log_error()
            self.signals.done.emit((self.generation, None, None), str(error))


class MetricsTask(QRunnable):
    def __init__(self, session_id):
        super().__init__()
        self.session_id = session_id
        self.signals = GamingTaskSignals()

    def run(self):
        try:
            values = sample()
            stored = record(self.session_id, values)
            self.signals.done.emit((self.session_id, values if stored else None), "")
        except Exception as error:
            log_error()
            self.signals.done.emit((self.session_id, None), str(error))


class SessionTask(QRunnable):
    def __init__(self, game=None, goal=None, boost=False):
        super().__init__()
        self.game, self.goal = game, goal
        self.boost = boost
        self.signals = GamingTaskSignals()

    def run(self):
        try:
            if self.boost:
                message = boost_game(self.game)
            elif self.game is None:
                message = end_session()
            else:
                message = start_session(self.game, self.goal)
            self.signals.done.emit(message, "")
        except Exception as error:
            log_error()
            self.signals.done.emit(None, str(error))
