"""Verify capture isolation without connecting to a central."""

import json
from pathlib import Path
import stat

from tools.amc_probe import capture


def test_capture_is_private_unique_and_silent(tmp_path: Path, capsys) -> None:
    folder = tmp_path / "captures"
    folder.mkdir(mode=0o755)
    for _ in range(2):
        with capture(folder) as record:
            record("in", {"command": "applyPatch", "private": "marker"})
    assert "marker" not in capsys.readouterr().out
    files = list(folder.iterdir())
    assert len(files) == 2
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for path in files:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert json.loads(path.read_text())["data"]["private"] == "marker"
