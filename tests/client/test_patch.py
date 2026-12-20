"""JSON Patch with the AMC index rules."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from custom_components.amc_cloud.client.patch import PatchError, apply_operation, apply_patch

from ..fake_cloud import CENTRAL_ID, central_document

ROOT = f"/centrals/{CENTRAL_ID}"


@pytest.fixture
def document() -> dict[str, Any]:
    return {"centrals": {CENTRAL_ID: central_document()}}


def zones(document: dict[str, Any]) -> list[dict[str, Any]]:
    items = document["centrals"][CENTRAL_ID]["data"][2]["list"]
    assert isinstance(items, list)
    return items


def test_list_number_is_the_entry_index_not_the_position(document: dict[str, Any]) -> None:
    # Zone with index 12 is the last entry (position 9): indexes 1, 4, 5 are missing.
    states = {"bit_on": 1, "bit_opened": 0, "bit_showHide": 1}
    apply_operation(
        document, {"op": "replace", "path": f"{ROOT}/data/2/list/12/states", "value": states}
    )
    assert zones(document)[9]["index"] == 12
    assert zones(document)[9]["states"] == states


def test_add_to_list_zero_inserts_at_the_head(document: dict[str, Any]) -> None:
    notification = {"name": "New event", "category": 3}
    apply_operation(document, {"op": "add", "path": f"{ROOT}/data/5/list/0", "value": notification})
    assert document["centrals"][CENTRAL_ID]["data"][5]["list"][0] == notification


def test_nested_add_below_an_entry(document: dict[str, Any]) -> None:
    event = {"name": "Tamper"}
    apply_operation(
        document,
        {"op": "add", "path": f"{ROOT}/data/2/list/3/notifications/0", "value": event},
    )
    assert zones(document)[2]["notifications"][0] == event


def test_replace_member_outside_lists(document: dict[str, Any]) -> None:
    apply_operation(document, {"op": "replace", "path": f"{ROOT}/data/5/unvisited", "value": "8"})
    assert document["centrals"][CENTRAL_ID]["data"][5]["unvisited"] == "8"


def test_remove_entry(document: dict[str, Any]) -> None:
    apply_operation(document, {"op": "remove", "path": f"{ROOT}/data/2/list/12"})
    assert [zone["index"] for zone in zones(document)][-1] == 11


def test_escaped_keys_and_regular_array_positions() -> None:
    document = {"a/b": {"~key": [1]}}
    apply_operation(document, {"op": "add", "path": "/a~1b/~0key/-", "value": 2})
    apply_operation(document, {"op": "replace", "path": "/a~1b/~0key/0", "value": 3})
    assert document == {"a/b": {"~key": [3, 2]}}


@pytest.mark.parametrize("index", ["-1", "+0", "00", "1", "-"])
def test_invalid_intermediate_position_does_not_mutate_the_document(index: str) -> None:
    document = {"items": [{"value": 1}]}
    with pytest.raises(PatchError):
        apply_operation(document, {"op": "remove", "path": f"/items/{index}/value"})
    assert document == {"items": [{"value": 1}]}


@pytest.mark.parametrize(
    "operation",
    [
        pytest.param({"op": "replace", "path": f"{ROOT}/data/2/list/99/states"}, id="no-entry"),
        pytest.param({"op": "replace", "path": f"{ROOT}/data/9/list/0/states"}, id="no-section"),
        pytest.param({"op": "move", "path": f"{ROOT}/data", "from": "/x"}, id="unsupported"),
        pytest.param({"op": "remove", "path": f"{ROOT}/missing"}, id="missing-member"),
        pytest.param({"op": "add", "path": ""}, id="root"),
    ],
)
def test_bad_operations_raise(document: dict[str, Any], operation: dict[str, Any]) -> None:
    with pytest.raises(PatchError):
        apply_operation(document, operation)


def test_apply_patch_skips_failures_and_reports_them(document: dict[str, Any]) -> None:
    before = copy.deepcopy(document)
    errors = apply_patch(
        document,
        [
            {"op": "replace", "path": f"{ROOT}/data/2/list/99/states", "value": {}},
            {"op": "replace", "path": f"{ROOT}/realName", "value": "Renamed"},
        ],
    )
    assert len(errors) == 1
    assert document["centrals"][CENTRAL_ID]["realName"] == "Renamed"
    assert before["centrals"][CENTRAL_ID]["data"] == document["centrals"][CENTRAL_ID]["data"]
