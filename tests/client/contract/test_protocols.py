"""Contract every registered protocol adapter must satisfy.

When you add a version, add its fixtures under tests/fixtures/v<N>/ and these
tests run for it automatically.
"""

from __future__ import annotations

import pytest

from custom_components.amc_cloud.client import (
    WHOLE_CENTRAL,
    AmcProtocolError,
    PartitionKind,
    PartitionRef,
    UnsupportedProtocolError,
    UserAuth,
    supported_versions,
)
from custom_components.amc_cloud.client.protocols import get_protocol, protocol_version

from ...fake_cloud import CENTRAL_ID, FIXTURES, load_fixture

VERSIONS = supported_versions()


def test_every_version_has_fixtures() -> None:
    for version in VERSIONS:
        assert (FIXTURES / f"v{version}" / "get_states_full.json").exists(), version


def test_absent_version_defaults_to_one() -> None:
    assert protocol_version({}) == 1
    assert protocol_version({"amcProtoVer": "2"}) == 2


@pytest.mark.parametrize("value", [None, "", 0, False, True, 1.5, "invalid", "0"])
def test_explicit_invalid_version_is_rejected(value: object) -> None:
    with pytest.raises(AmcProtocolError, match="invalid protocol version"):
        protocol_version({"amcProtoVer": value})


@pytest.mark.parametrize("version", VERSIONS)
def test_fixture_declares_its_version(version: int) -> None:
    raw = load_fixture(version, "get_states_full.json")["centrals"][CENTRAL_ID]
    assert protocol_version(raw) == version


@pytest.mark.parametrize("version", VERSIONS)
def test_parse_builds_a_complete_snapshot(version: int) -> None:
    protocol = get_protocol(version)
    raw = load_fixture(version, "get_states_full.json")["centrals"][CENTRAL_ID]
    snapshot = protocol.parse(CENTRAL_ID, raw)
    assert snapshot.central_id == CENTRAL_ID
    assert snapshot.protocol_version == version
    assert snapshot.name
    assert snapshot.partitions
    assert snapshot.zones
    keys = [partition.key for partition in snapshot.partitions]
    assert len(keys) == len(set(keys))
    assert len({zone.index for zone in snapshot.zones}) == len(snapshot.zones)


@pytest.mark.parametrize("version", VERSIONS)
@pytest.mark.parametrize("arm", [True, False])
@pytest.mark.parametrize(
    "target",
    [PartitionRef(PartitionKind.GROUP, 1), PartitionRef(PartitionKind.AREA, 0), WHOLE_CENTRAL],
)
def test_set_state_fields(version: int, arm: bool, target: object) -> None:
    protocol = get_protocol(version)
    auth = UserAuth("1234", 0) if protocol.capabilities.requires_user_pin else None
    if target is WHOLE_CENTRAL and not protocol.capabilities.whole_central_command:
        pytest.skip("whole-central commands not supported")
    fields = protocol.set_state_fields(target, arm=arm, auth=auth)  # type: ignore[arg-type]
    assert {"group", "index", "state"} <= fields.keys()
    assert "command" not in fields
    assert "token" not in fields
    # The cloud only acts on JSON booleans: 1 and null are silently ignored.
    assert fields["state"] is arm


def test_unknown_version_is_refused() -> None:
    with pytest.raises(UnsupportedProtocolError) as err:
        get_protocol(99)
    assert err.value.version == 99


def test_contract_folder_layout() -> None:
    # Keep fixtures per version so adding v2/v3 is just a new folder.
    assert sorted(p.name for p in FIXTURES.iterdir() if p.is_dir()) == [f"v{v}" for v in VERSIONS]
