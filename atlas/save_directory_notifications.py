"""Windows directory notifications without polling or opening game saves."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import threading
from pathlib import Path
from typing import Callable

LOGGER = logging.getLogger(__name__)
FILE_NOTIFY_CHANGE_FILE_NAME = 0x00000001
FILE_NOTIFY_CHANGE_SIZE = 0x00000008
FILE_NOTIFY_CHANGE_LAST_WRITE = 0x00000010
INFINITE = 0xFFFFFFFF
INVALID_HANDLE = ctypes.c_void_p(-1).value


class SaveDirectoryNotifications:
    def __init__(self, directory: Path, on_change: Callable[[], None]):
        self.directory = directory
        self.on_change = on_change
        self._kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        signatures = {
            "CreateEventW": (wintypes.HANDLE, ctypes.c_void_p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR),
            "SetEvent": (wintypes.BOOL, wintypes.HANDLE),
            "CloseHandle": (wintypes.BOOL, wintypes.HANDLE),
            "FindFirstChangeNotificationW": (wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL, wintypes.DWORD),
            "FindNextChangeNotification": (wintypes.BOOL, wintypes.HANDLE),
            "FindCloseChangeNotification": (wintypes.BOOL, wintypes.HANDLE),
            "WaitForMultipleObjects": (wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE),
                                       wintypes.BOOL, wintypes.DWORD),
        }
        for name, (result, *parameters) in signatures.items():
            function = getattr(self._kernel, name)
            function.restype = result
            function.argtypes = parameters
        self._stop = None
        self._change = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._stop = self._kernel.CreateEventW(None, True, False, None)
        if not self._stop:
            raise ctypes.WinError(ctypes.get_last_error())
        self._change = self._kernel.FindFirstChangeNotificationW(
            str(self.directory), False, FILE_NOTIFY_CHANGE_FILE_NAME | FILE_NOTIFY_CHANGE_SIZE | FILE_NOTIFY_CHANGE_LAST_WRITE,
        )
        if not self._change or self._change == INVALID_HANDLE:
            error = ctypes.WinError(ctypes.get_last_error())
            self._kernel.CloseHandle(self._stop)
            self._stop = None
            raise error
        self._thread = threading.Thread(target=self._wait, name="fc26-save-notifications", daemon=True)
        self._thread.start()

    def _wait(self) -> None:
        try:
            handles = (wintypes.HANDLE * 2)(self._stop, self._change)
            while True:
                result = self._kernel.WaitForMultipleObjects(2, handles, False, INFINITE)
                if result == 0:
                    return
                if result != 1 or not self._kernel.FindNextChangeNotification(self._change):
                    LOGGER.warning("FC26 save notifications stopped: Windows error %d", ctypes.get_last_error())
                    return
                self.on_change()
        finally:
            self._kernel.FindCloseChangeNotification(self._change)

    def stop(self) -> None:
        if self._stop and self._thread:
            self._kernel.SetEvent(self._stop)
            self._thread.join(timeout=5)
            if not self._thread.is_alive():
                self._kernel.CloseHandle(self._stop)
                self._stop = None

    def is_running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())
