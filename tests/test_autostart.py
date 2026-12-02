from __future__ import annotations

import sys
import uuid
from pathlib import Path

import pytest

from chronoglass.core import autostart as service


def test_packaged_launch_spec_uses_real_exe(monkeypatch, tmp_path):
    exe = tmp_path / "ChronoGlass.exe"
    exe.write_bytes(b"")
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "argv", [str(exe)])
    monkeypatch.setattr(sys, "executable", str(tmp_path / "python.exe"))
    assert service._packaged_executable() == exe
    spec = service.get_launch_spec()
    assert spec.runtime == exe
    assert spec.arguments == "--autostart"
    assert spec.working_dir == tmp_path
    assert spec.command == f'"{exe}" --autostart'


@pytest.mark.skipif(not hasattr(__import__("sys"), "platform") or __import__("sys").platform != "win32", reason="Windows only")
def test_dual_autostart_writes_and_removes(tmp_path):
    value_name = f"ChronoGlassTest-{uuid.uuid4().hex[:8]}"
    shortcut = tmp_path / "ChronoGlassTest.lnk"
    try:
        result = service.enable_autostart(
            value_name=value_name,
            shortcut_path=shortcut,
        )
        assert result.registry_ok is True
        assert result.shortcut_ok is True
        assert result.ok is True
        assert "--autostart" in result.command
        details = service.autostart_details(value_name=value_name, shortcut_path=shortcut)
        assert details["registry_ok"] is True
        assert details["shortcut_exists"] is True
        assert "--autostart" in details["shortcut_arguments"]
        assert details["ok"] is True
    finally:
        disable = service.disable_autostart(value_name=value_name, shortcut_path=shortcut)
        assert disable.registry_ok is True
        assert not service.autostart_details(value_name=value_name, shortcut_path=shortcut)["ok"]
