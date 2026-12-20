"""Exercise the standalone probe with synthetic data only."""

import json
from pathlib import Path
import stat
import sys
from unittest.mock import patch

import pytest

from custom_components.amc_cloud.client import AmcCloudClient
from tools import amc_probe

from .fake_cloud import CENTRAL_ID, CENTRAL_PASSWORD, EMAIL, PASSWORD, FakeAmcCloud


def test_capture_is_private_unique_and_silent(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "captures"
    folder.mkdir(mode=0o755)
    for _ in range(2):
        with amc_probe.capture(folder) as record:
            record("in", {"command": "applyPatch", "private": "marker"})
    assert "marker" not in capsys.readouterr().out
    files = list(folder.iterdir())
    assert len(files) == 2
    assert stat.S_IMODE(folder.stat().st_mode) == 0o700
    for path in files:
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        assert json.loads(path.read_text())["data"]["private"] == "marker"


@pytest.mark.parametrize("fail_dump", [False, True])
async def test_probe_closes_client_and_keeps_snapshot_anonymous(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fake_cloud: FakeAmcCloud,
    amc_client: AmcCloudClient,
    fail_dump: bool,
) -> None:
    monkeypatch.setattr(amc_probe, "ROOT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["amc_probe.py", "snapshot", "--dump"])
    monkeypatch.setattr(amc_probe, "setting", lambda name, secret=False: "unused")
    fake_cloud.central["realName"] = "private-panel"
    fake_cloud.central["data"][2]["list"][0]["name"] = "private-zone"
    with patch("tools.amc_probe.amc.AmcCloudClient", return_value=amc_client):
        if fail_dump:
            with (
                patch.object(amc_probe, "dump", side_effect=BrokenPipeError),
                pytest.raises(BrokenPipeError),
            ):
                await amc_probe.main()
        else:
            assert await amc_probe.main() == 0
    assert not amc_client.connected
    assert not fake_cloud.sent("setStates")
    output = capsys.readouterr().out
    assert "Model X412" in output
    if not fail_dump:
        assert '"zones"' in output
    private = (CENTRAL_ID, EMAIL, PASSWORD, CENTRAL_PASSWORD, "private-panel", "private-zone")
    assert all(value not in output for value in private)
