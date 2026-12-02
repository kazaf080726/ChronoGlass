"""Prevent the Windows display/system from sleeping during playback."""

from __future__ import annotations

import ctypes
import logging

logger = logging.getLogger(__name__)

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002


class ExecutionStateGuard:
    def __init__(self) -> None:
        self._active = False

    def acquire(self) -> bool:
        if self._active:
            return True
        try:
            result = ctypes.windll.kernel32.SetThreadExecutionState(
                ES_CONTINUOUS | ES_SYSTEM_REQUIRED | ES_DISPLAY_REQUIRED
            )
            self._active = bool(result)
            if self._active:
                logger.info("Screensaver/sleep inhibited during playback")
            else:
                logger.warning("SetThreadExecutionState returned 0")
            return self._active
        except Exception as exc:
            logger.warning("Could not inhibit screensaver: %s", exc)
            return False

    def release(self) -> None:
        if not self._active:
            return
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            logger.info("Screensaver/sleep inhibition released")
        except Exception:
            logger.exception("Could not release execution-state guard")
        finally:
            self._active = False

    @property
    def active(self) -> bool:
        return self._active
