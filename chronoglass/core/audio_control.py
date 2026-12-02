"""Windows system-audio helpers for P1 playback.

ChronoGlass mutes *other applications'* audio sessions, never the whole output
endpoint, so its own player remains audible.  Original mute states are restored
when playback finishes.  Failures are reported, never fatal.
"""

from __future__ import annotations

import logging
import os
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


@dataclass
class SessionMuteState:
    identifier: str
    muted: int


@dataclass
class AudioMuteResult:
    ok: bool
    message: str
    muted_count: int = 0
    states: list[SessionMuteState] = field(default_factory=list)


def _sessions():
    from pycaw.pycaw import AudioUtilities

    return AudioUtilities.GetAllSessions()


def mute_other_sessions() -> AudioMuteResult:
    """Mute every audio session except this process; return prior states."""
    our_pid = os.getpid()
    states: list[SessionMuteState] = []
    try:
        sessions = _sessions()
    except Exception as exc:
        logger.warning("Could not enumerate audio sessions: %s", exc)
        return AudioMuteResult(False, f"无法访问系统音频会话: {exc}")
    muted = 0
    for session in sessions:
        try:
            if int(getattr(session, "ProcessId", 0) or 0) == our_pid:
                continue
            volume = getattr(session, "SimpleAudioVolume", None)
            if volume is None:
                continue
            identifier = str(getattr(session, "Identifier", "") or "")
            if not identifier:
                continue
            previous = int(volume.GetMute())
            states.append(SessionMuteState(identifier, previous))
            if previous == 0:
                volume.SetMute(1, None)
                muted += 1
        except Exception as exc:
            logger.debug("Skipping audio session: %s", exc)
    logger.info("Muted other audio sessions: %d (captured %d)", muted, len(states))
    return AudioMuteResult(True, f"已静音 {muted} 个其它音频会话", muted, states)


def restore_sessions(states: list[SessionMuteState]) -> bool:
    if not states:
        return True
    desired = {state.identifier: state.muted for state in states}
    restored = 0
    try:
        sessions = _sessions()
    except Exception as exc:
        logger.warning("Could not enumerate audio sessions for restore: %s", exc)
        return False
    for session in sessions:
        try:
            identifier = str(getattr(session, "Identifier", "") or "")
            if identifier not in desired:
                continue
            volume = getattr(session, "SimpleAudioVolume", None)
            if volume is None:
                continue
            volume.SetMute(int(desired[identifier]), None)
            restored += 1
        except Exception as exc:
            logger.debug("Could not restore session %s: %s", identifier, exc)
    logger.info("Restored audio sessions: %d / %d", restored, len(states))
    return True
