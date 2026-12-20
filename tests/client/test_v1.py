"""Protocol version 1 specifics, on the anonymised X412/3.73 dump."""

from __future__ import annotations

import pytest

from custom_components.amc_cloud.client import (
    WHOLE_CENTRAL,
    ArmState,
    CentralSnapshot,
    PartitionKind,
    PartitionRef,
    SystemItemKind,
    Target,
)
from custom_components.amc_cloud.client.protocols import get_protocol

from ..fake_cloud import CENTRAL_ID, central_document

GROUP_0 = PartitionRef(PartitionKind.GROUP, 0)
GROUP_1 = PartitionRef(PartitionKind.GROUP, 1)


@pytest.fixture
def snapshot() -> CentralSnapshot:
    return get_protocol(1).parse(CENTRAL_ID, central_document())


def test_header(snapshot: CentralSnapshot) -> None:
    assert (snapshot.name, snapshot.model, snapshot.firmware) == ("Home", "X412", "3.73")


def test_partitions(snapshot: CentralSnapshot) -> None:
    assert [p.key for p in snapshot.partitions] == [
        "group_0",
        "group_1",
        "area_0",
        "area_1",
        "area_2",
    ]
    first = snapshot.partition(GROUP_0)
    second = snapshot.partition(GROUP_1)
    assert first is not None
    assert second is not None
    assert first.arm_state is ArmState.ARMED
    assert second.arm_state is ArmState.DISARMED


def test_zones(snapshot: CentralSnapshot) -> None:
    assert [z.index for z in snapshot.zones] == [0, 2, 3, 6, 7, 8, 9, 10, 11, 12]
    door = snapshot.zone(0)
    assert door is not None
    assert (door.open, door.bypassed, door.armed) == (False, False, True)
    assert door.partitions == {"group_0", "group_1", "area_0"}
    open_zone = snapshot.zone(12)
    assert open_zone is not None
    assert (open_zone.open, open_zone.fault, open_zone.armed) == (True, False, False)


def test_system_status(snapshot: CentralSnapshot) -> None:
    kinds = {item.index: item.kind for item in snapshot.system}
    assert kinds[2] is SystemItemKind.POWER
    battery = snapshot.system_item(1)
    assert battery is not None
    assert battery.kind is SystemItemKind.BATTERY
    assert battery.level == 100  # progress 15 of 15
    gsm = snapshot.system_item(0)
    assert gsm is not None
    assert gsm.level == 0


def test_levels_round_down_like_the_app() -> None:
    raw = central_document()
    system = next(section for section in raw["data"] if section["index"] == 4)
    gsm = next(item for item in system["list"] if item["index"] == 0)
    gsm["states"]["progress"] = 10
    item = get_protocol(1).parse(CENTRAL_ID, raw).system_item(0)
    assert item is not None
    assert item.level == 66  # 10 of 15


def test_zone_lookup_and_export_use_sparse_ids_in_panel_order() -> None:
    raw = central_document()
    raw["data"][2]["list"].reverse()
    snapshot = get_protocol(1).parse(CENTRAL_ID, raw)
    expected = [12, 11, 10, 9, 8, 7, 6, 3, 2, 0]
    assert list(snapshot.zones_by_index) == expected
    assert all(snapshot.zone(zone.index) is zone for zone in snapshot.zones)
    assert snapshot.zone(1) is None
    exported = snapshot.as_dict()
    assert "zones_by_index" not in exported
    assert [zone["index"] for zone in exported["zones"]] == expected


def test_triggered_when_armed_with_alarm() -> None:
    raw = central_document()
    raw["data"][0]["list"][0]["states"]["redalert"] = 1
    snapshot = get_protocol(1).parse(CENTRAL_ID, raw)
    partition = snapshot.partition(GROUP_0)
    assert partition is not None
    assert partition.arm_state is ArmState.TRIGGERED


def test_hidden_entries_are_skipped() -> None:
    raw = central_document()
    raw["data"][0]["list"][1]["states"]["bit_showHide"] = 0
    snapshot = get_protocol(1).parse(CENTRAL_ID, raw)
    assert snapshot.partition(GROUP_1) is None


@pytest.mark.parametrize(
    ("target", "arm", "expected"),
    [
        pytest.param(GROUP_1, True, {"group": 0, "index": 1, "state": True}, id="arm-group"),
        pytest.param(
            PartitionRef(PartitionKind.AREA, 2),
            False,
            {"group": 1, "index": 2, "state": False},
            id="disarm-area",
        ),
        pytest.param(WHOLE_CENTRAL, True, {"group": -1, "index": -1, "state": True}, id="central"),
    ],
)
def test_set_state_fields(target: Target, arm: bool, expected: dict[str, object]) -> None:
    assert get_protocol(1).set_state_fields(target, arm=arm, auth=None) == expected


def test_active_zone_is_open_not_faulty() -> None:
    # Live capture: motion in front of zone 3; the central also flags anomaly.
    raw = central_document(name="get_states_zone_active.json")
    snapshot = get_protocol(1).parse(CENTRAL_ID, raw)
    zone = snapshot.zone(3)
    assert zone is not None
    assert (zone.open, zone.fault, zone.armed) == (True, False, False)
    for ref in (GROUP_0, PartitionRef(PartitionKind.AREA, 1)):
        partition = snapshot.partition(ref)
        assert partition is not None
        assert partition.arm_state is ArmState.DISARMED
        assert not partition.ready


def test_anomaly_without_opening_is_a_fault() -> None:
    raw = central_document()
    raw["data"][2]["list"][0]["states"]["anomaly"] = 1
    zone = get_protocol(1).parse(CENTRAL_ID, raw).zone(0)
    assert zone is not None
    assert (zone.open, zone.fault) == (False, True)


def test_memberships_come_from_son_ids() -> None:
    # Current replies list only the entry itself in "filters": membership is in
    # "sonIDs", a bit mask of children (groups -> areas -> zones).
    snapshot = get_protocol(1).parse(
        CENTRAL_ID, central_document(name="get_states_zone_active.json")
    )
    window = snapshot.zone(2)
    motion = snapshot.zone(3)
    outside = snapshot.zone(12)
    assert window is not None
    assert motion is not None
    assert outside is not None
    assert window.partitions == {"area_0", "group_0", "group_1"}
    assert motion.partitions == {"area_1", "group_0"}
    assert outside.partitions == frozenset()


def test_old_and_new_membership_encodings_agree() -> None:
    old = get_protocol(1).parse(CENTRAL_ID, central_document())
    new = get_protocol(1).parse(CENTRAL_ID, central_document(name="get_states_zone_active.json"))
    for zone in new.zones:
        before = old.zone(zone.index)
        assert before is not None
        assert zone.partitions == before.partitions, zone.index
