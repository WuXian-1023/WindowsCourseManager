"""在线请求运行于 Qt 线程池，界面更新留在主线程。"""
from PySide6.QtCore import QObject, QRunnable, QThreadPool, Qt, Signal, Slot


class _Result(QObject):
    done = Signal(object, object)


class _Job(QRunnable):
    def __init__(self, work):
        super().__init__()
        self.work = work
        self.result = _Result()

    def run(self):
        try:
            value = self.work()
        except Exception as error:
            self.result.done.emit(None, error)
        else:
            self.result.done.emit(value, None)


class Task(QObject):
    busy_changed = Signal(bool)

    def __init__(self, parent):
        super().__init__(parent)
        self.job = None
        self.callback = None

    @property
    def busy(self):
        return self.job is not None

    def start(self, work, callback):
        if self.busy:
            return
        self.job = _Job(work)
        self.callback = callback
        self.job.result.done.connect(self._complete, Qt.QueuedConnection)
        self.busy_changed.emit(True)
        QThreadPool.globalInstance().start(self.job)

    @Slot(object, object)
    def _complete(self, value, error):
        callback = self.callback
        self.job = self.callback = None
        self.busy_changed.emit(False)
        callback(value, error)
