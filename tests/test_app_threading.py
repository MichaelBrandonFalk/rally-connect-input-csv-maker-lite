from __future__ import annotations

import queue
import sys
import threading
from pathlib import Path
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rally_connect_input_csv_maker.app import RallyConnectApp


class _FakeApp:
    def __init__(self) -> None:
        self._main_thread_id = threading.get_ident() + 1
        self._ui_queue: queue.Queue[tuple[str, tuple[str, ...]]] = queue.Queue()

    def _append_log(self, message: str) -> None:
        raise AssertionError(f"Tk log widget should not be touched from worker thread: {message}")


class AppThreadingTests(TestCase):
    def test_worker_log_calls_are_queued_for_main_thread(self) -> None:
        app = _FakeApp()

        RallyConnectApp._log(app, "Writing workbook and CSV...")

        self.assertEqual(app._ui_queue.get_nowait(), ("log", ("Writing workbook and CSV...",)))

    def test_worker_error_dialogs_are_queued_for_main_thread(self) -> None:
        app = _FakeApp()

        RallyConnectApp._show_error(app, "Build failed", "boom")

        self.assertEqual(app._ui_queue.get_nowait(), ("error", ("Build failed", "boom")))
