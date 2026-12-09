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
