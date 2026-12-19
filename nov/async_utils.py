"""把阻塞任务放到后台线程执行，并保证回调在 Qt 主线程运行。"""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, Signal

log = logging.getLogger(__name__)


class AsyncRunner(QObject):
    _done = Signal(int, bool, object)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._callbacks: dict[int, tuple] = {}
        self._seq = 0
        self._done.connect(self._handle)

    def submit(self, fn, on_ok, on_err) -> int:
        self._seq += 1
        task_id = self._seq
        self._callbacks[task_id] = (on_ok, on_err)

        def work() -> None:
            try:
                result = fn()
                ok = True
                payload = result
            except Exception as exc:  # noqa: BLE001 - 把错误交给回调展示
                ok = False
                payload = str(exc) or exc.__class__.__name__
            try:
                self._done.emit(task_id, ok, payload)
            except RuntimeError:
                pass

        threading.Thread(target=work, name=f"nov-task-{task_id}", daemon=True).start()
        return task_id

    def _handle(self, task_id: int, ok: bool, payload) -> None:
        callbacks = self._callbacks.pop(task_id, None)
        if not callbacks:
            return
        on_ok, on_err = callbacks
        try:
            if ok:
                on_ok(payload)
            else:
                on_err(payload)
        except Exception:  # noqa: BLE001
            log.exception("Async callback failed")
