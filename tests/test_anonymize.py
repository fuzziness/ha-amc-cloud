"""Check fixture sanitization with synthetic credentials."""

import json
from pathlib import Path

import pytest

from tools.anonymize import FAKE_CENTRAL, Anonymizer, main


@pytest.mark.parametrize("key", ["pin", "userPIN", "code"])
@pytest.mark.parametrize("value", [1234, "1234", [1234], {"number": 1234}])
def test_pin_redaction_depends_on_the_key(key: str, value: object) -> None:
    record = {"users": [{"index": 2, key: value}], "token": None}
    assert Anonymizer().rewrite(record) == {"users": [{"index": 2, key: "0000"}], "token": None}


def test_bare_reply_and_scalar_patches_are_sanitized(tmp_path: Path) -> None:
    central = "A" * 32
    raw = {"data": [{"index": 2, "list": [{"index": 4, "name": "private-room"}]}]}
    ops = [
        {"op": "replace", "path": f"/centrals/{central}/userPIN", "value": 1234},
        {"op": "replace", "path": f"/centrals/{central}/data/2/list/4/name", "value": "new-room"},
    ]
    source, output = tmp_path / "input.jsonl", tmp_path / "output.jsonl"
    records = [{central: raw}, {"command": "applyPatch", "patch": ops}]
    source.write_text(
        "".join(
            json.dumps({"dir": "in", "t": "private-time", "data": record}) + "\n"
            for record in records
        )
    )
    assert main(["anonymize", str(source), str(output)]) == 0
    text = output.read_text()
    assert all(value not in text for value in (central, "private-room", "new-room", "private-time"))
    reply, patch = (json.loads(line)["data"] for line in text.splitlines())
    assert reply["centrals"][FAKE_CENTRAL]["data"][0]["list"][0]["name"] == "Zone 4"
    assert [operation["value"] for operation in patch["patch"]] == ["0000", "Entry"]


@pytest.mark.parametrize("message", [{"command": "new"}, {"command": "getStates", "newField": 1}])
def test_unknown_format_never_overwrites_output(tmp_path: Path, message: object) -> None:
    source, output = tmp_path / "input.json", tmp_path / "output.json"
    source.write_text(json.dumps(message))
    output.write_text("existing")
    with pytest.raises(ValueError, match="unrecognized"):
        main(["anonymize", str(source), str(output)])
    assert output.read_text() == "existing"


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("/centrals/invalid/name", "invalid central id"),
        (f"/centrals/{FAKE_CENTRAL}/unknown", "unknown patch field"),
        (f"/centrals/{FAKE_CENTRAL}/password/index", "nested sensitive field"),
    ],
)
def test_unsafe_patch_paths_are_rejected(path: str, reason: str) -> None:
    with pytest.raises(ValueError, match=reason):
        Anonymizer().patch({"op": "remove", "path": path})


def test_private_text_and_media_are_discarded() -> None:
    data = {
        "status": "working private-marker",
        "realName": "private-marker",
        "message": "private-marker",
        "user": {"name": "private-marker", "surname": "private-marker"},
        "ipCameras": [{"url": "private-marker"}],
        "videos": ["private-marker"],
    }
    result = Anonymizer().message({"A" * 32: data})["centrals"][FAKE_CENTRAL]
    assert "private-marker" not in json.dumps(result)
    assert result["status"] == "working"
    assert result["ipCameras"] == result["videos"] == []


def test_user_codes_are_replaced_everywhere() -> None:
    central = "A" * 32
    user = {"name": "private-user", "index": 3, "exclusionLists": {"2": [True, [5]]}}
    reply = {
        "command": "getStates",
        "centrals": {central: {"data": [{"index": 7, "users": {"4321": user}}]}},
    }
    command = {"command": "setStates", "centralID": central, "userPIN": "4321", "userIdx": 3}
    path = f"/centrals/{central}/data/7/users/4321/name"
    patch = {
        "command": "applyPatch",
        "patch": [{"op": "replace", "path": path, "value": "private-user"}],
    }
    anonymizer = Anonymizer()
    anonymizer.learn_names(reply)
    result = [anonymizer.message(message) for message in (reply, command, patch)]
    assert all(value not in json.dumps(result) for value in ("4321", "private-user"))
    users = result[0]["centrals"][FAKE_CENTRAL]["data"][0]["users"]
    assert users == {"0000": {"name": "User 3", "index": 3, "exclusionLists": {"2": [True, [5]]}}}
    assert (result[1]["userPIN"], result[1]["userIdx"]) == ("0000", 3)
    assert result[2]["patch"][0] == {
        "op": "replace",
        "path": f"/centrals/{FAKE_CENTRAL}/data/7/users/0000/name",
        "value": "User 3",
    }
