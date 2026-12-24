"""Exécute un travail long hors de l'interface."""
import threading
from contextlib import suppress

from PySide6.QtCore import QObject, Qt, Signal, Slot

_alive = set()


class Task(QObject):
    """Les signaux publics sont toujours émis dans le fil de l'interface."""
    done, failed, progress = Signal(object), Signal(object), Signal(object)
    _event = Signal(object, object)

    def __init__(self, work):
        super().__init__()
        self.work = work
        self._event.connect(self._deliver, Qt.QueuedConnection)
        _alive.add(self)  # l'objet doit survivre à la fonction qui l'a créé

    def start(self):
        threading.Thread(target=self._run, daemon=True).start()
        return self

    def report(self, fraction):
        """À appeler depuis `work` pour signaler l'avancement."""
        self._event.emit("progress", fraction)

    def _run(self):
        try:
            event = "done", self.work(self)
        except Exception as e:  # noqa: BLE001 - transmis à l'interface
            event = "failed", e
        with suppress(RuntimeError):  # l'application s'est fermée entre-temps
            self._event.emit(*event)

    @Slot(object, object)
    def _deliver(self, name, value):
        if name != "progress":
            _alive.discard(self)
        getattr(self, name).emit(value)


def run(work, done, failed):
    """`work(task)` tourne en arrière-plan ; `done` et `failed` dans l'interface."""
    task = Task(work)
    task.done.connect(done)
    task.failed.connect(failed)
    return task.start()
