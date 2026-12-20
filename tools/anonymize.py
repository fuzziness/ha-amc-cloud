"""Turn live AMC cloud messages into fixtures that are safe to publish.

Usage:
    python tools/anonymize.py INPUT [OUTPUT]

INPUT is a JSON message (e.g. a getStates reply) or a JSONL capture written
by tools/amc_probe.py. Central ids, account data, credentials, PINs and the
names of groups, areas, zones, outputs and users are replaced consistently,
including inside notification texts. Always review the output before
committing it.
"""

from __future__ import annotations

from collections.abc import Iterable
import json
from pathlib import Path
import re
import sys
from typing import Any

FAKE_CENTRAL = "0123456789ABCDEF0123456789ABCDEF"
CENTRAL_ID = re.compile(r"^[0-9A-Fa-f]{32}$")
REPLACEMENTS = {
    "email": "user@example.com",
    "password": "**password**",
    "token": "SESSION-TOKEN",
    "centralUsername": "central-user",
    "centralPassword": "central-password",
    "regCode": "REG-CODE",
    "regUrl": "amcapp://registration?regCode=",
    "random": "000000",
    "deviceToken": "DEVICE-TOKEN",
    "surname": "Doe",
    # When alarms and faults happened says too much about a household.
    "serverDate": "Thu, 01 Jan 2026 00:00:00 GMT",
    "centralDate": "2026-01-01 00:00:00 +0000",
}
# Codes of central users. On versions 2 to 4 they are also the keys of
# section 7 ``users``; each code is replaced by the same fake code everywhere.
PIN_FIELDS = {"userPIN", "pin", "code"}
SENSITIVE = set(REPLACEMENTS) | PIN_FIELDS
SECTION_LABELS = {0: "Group", 1: "Area", 2: "Zone", 3: "Output", 7: "User"}
COMMANDS = {"loginUser", "getStates", "setStates", "applyPatch", "checkCentrals"}
FIELDS = SENSITIVE | {
    "Id",
    "amcProtoVer",
    "anomaly",
    "anomalyCount",
    "armedCount",
    "bit_armed",
    "bit_exludable",
    "bit_notReady",
    "bit_on",
    "bit_opened",
    "bit_showHide",
    "category",
    "centralGroup",
    "centralID",
    "centralIndex",
    "centrals",
    "command",
    "data",
    "exclusionLists",
    "filters",
    "generalStates",
    "group",
    "index",
    "installerEnabled",
    "ipCameras",
    "layout",
    "list",
    "message",
    "name",
    "notifications",
    "patch",
    "progress",
    "realName",
    "redalert",
    "redalertCount",
    "remote",
    "remoteCount",
    "sonIDs",
    "state",
    "states",
    "status",
    "statusID",
    "unvisited",
    "user",
    "userIdx",
    "userIndex",
    "userState",
    "users",
    "video",
    "videos",
    "visited",
}


class Anonymizer:
    """Replace personal data consistently across many messages."""

    def __init__(self) -> None:
        self.centrals: dict[str, str] = {}
        self.names: dict[str, str] = {}
        self.pins: dict[str, str] = {}

    def central(self, value: str) -> str:
        if not isinstance(value, str) or not CENTRAL_ID.fullmatch(value):
            raise ValueError("invalid central id")
        if value not in self.centrals:
            n = len(self.centrals)
            self.centrals[value] = FAKE_CENTRAL if n == 0 else f"{n:032X}"
        return self.centrals[value]

    def pin(self, value: Any) -> str:
        """Return a fake user code, the same one for the same real code."""
        if type(value) is not int and not isinstance(value, str):
            return "0000"
        real = str(value)
        if real not in self.pins:
            self.pins[real] = f"{len(self.pins):04d}"
        return self.pins[real]

    def learn_names(self, message: Any) -> None:
        """Collect names of sections 0-3 and users before rewriting texts."""
        for central in _centrals(message):
            for section in central.get("data") or []:
                if not isinstance(section, dict):
                    continue
                index = section.get("index")
                if not isinstance(index, int) or index not in SECTION_LABELS:
                    continue
                self._learn_entries(section.get("list") or [], SECTION_LABELS[index])
                users = section.get("users")
                if isinstance(users, dict):
                    # User keys are codes. Only the entry index is safe for a label.
                    self._learn_entries(users.values(), "User")

    def _learn_entries(self, entries: Iterable[Any], label: str) -> None:
        for entry in entries:
            if not isinstance(entry, dict) or type(entry.get("index")) is not int:
                continue
            if name := entry.get("name"):
                self.names.setdefault(str(name).strip(), f"{label} {entry['index']}")

    def message(self, value: Any) -> Any:
        if not isinstance(value, dict):
            raise ValueError("unrecognized cloud message")
        if "command" not in value:
            if not _bare(value):
                raise ValueError("unrecognized cloud message")
            value = {"command": "getStates", "layout": None, "status": "ok", "centrals": value}
        if not isinstance(value["command"], str) or value["command"] not in COMMANDS:
            raise ValueError("unrecognized cloud command")
        return self.rewrite(value)

    def patch(self, operation: Any) -> dict[str, Any]:
        if not isinstance(operation, dict) or operation.get("op") not in (
            "add",
            "replace",
            "remove",
        ):
            raise ValueError("unsupported patch operation")
        path = operation.get("path")
        parts = path.split("/") if isinstance(path, str) else []
        if len(parts) < 4 or parts[:2] != ["", "centrals"]:
            raise ValueError("unsupported patch path")
        for token in parts[3:]:
            if token not in FIELDS and not re.fullmatch(r"[0-9]+|-", token):
                raise ValueError("unknown patch field")
        if any(token in SENSITIVE for token in parts[3:-1]):
            raise ValueError("unsupported nested sensitive field")
        parts[2] = self.central(parts[2])
        for position in range(4, len(parts)):
            if parts[position - 1] == "users":
                parts[position] = self.pin(parts[position])
        result = {"op": operation["op"], "path": "/".join(parts)}
        if operation["op"] != "remove":
            result["value"] = self.rewrite(operation["value"], parts[-1])
        return result

    def rewrite(self, value: Any, key: str | None = None) -> Any:
        """Redact fields before descending, regardless of the incoming value type."""
        if key in REPLACEMENTS and value is not None:
            return REPLACEMENTS[key]
        if key in PIN_FIELDS and value is not None:
            return self.pin(value)
        match key:
            case "name":
                return self.names.get(str(value).strip(), "Entry")
            case "realName":
                return "Home"
            case "videos" | "ipCameras":
                return []
            case "message" | "userState":
                return "redacted"
            case "centralID":
                return self.central(value)
            case "patch":
                if not isinstance(value, list):
                    raise ValueError("unsupported patch")
                return [self.patch(operation) for operation in value]
        return self._rewrite_value(value, key)

    def _rewrite_value(self, value: Any, key: str | None) -> Any:
        if isinstance(value, dict):
            return self._rewrite_object(value, key)
        if isinstance(value, list):
            return [self.rewrite(item, key) for item in value]
        if isinstance(value, str):
            return _rewrite_text(value, key)
        return value

    def _rewrite_object(self, value: dict[str, Any], key: str | None) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for item_key, item in value.items():
            if key == "users" and re.fullmatch(r"[0-9]+", item_key):
                new_key = self.pin(item_key)
            elif key == "centrals" and CENTRAL_ID.fullmatch(item_key):
                new_key = self.central(item_key)
            elif item_key in FIELDS or (
                key == "exclusionLists" and re.fullmatch(r"[0-9]+", item_key)
            ):
                new_key = item_key
            else:
                raise ValueError("unrecognized cloud field")
            result[new_key] = self.rewrite(item, item_key)
        if key == "user" and "name" in result:
            result["name"] = "Jane"
        return result


def _rewrite_text(value: str, key: str | None) -> str:
    if key == "command" and value in COMMANDS:
        return value
    if key == "status":
        if value.startswith("working "):
            return "working"
        return value if value in ("working", "ok", "ko", "error", "Logged") else "redacted"
    if key == "layout" and value == "list":
        return value
    if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", value):
        return value
    return "redacted"


def _bare(message: dict[str, Any]) -> bool:
    return bool(message) and all(
        CENTRAL_ID.fullmatch(key) and isinstance(value, dict) for key, value in message.items()
    )


def _centrals(message: Any) -> list[dict[str, Any]]:
    if isinstance(message, dict) and _bare(message):
        return list(message.values())
    centrals = message.get("centrals") if isinstance(message, dict) else None
    if isinstance(centrals, dict):
        return [c for c in centrals.values() if isinstance(c, dict)]
    return []


def main(argv: list[str]) -> int:
    if len(argv) not in (2, 3):
        print(__doc__)
        return 2
    source = Path(argv[1])
    raw = source.read_text(encoding="utf-8")
    anonymizer = Anonymizer()
    if source.suffix == ".jsonl":
        records = [json.loads(line) for line in raw.splitlines() if line.strip()]
        for record in records:
            anonymizer.learn_names(record.get("data"))
        lines = []
        for record in records:
            if record.get("dir") not in ("in", "out"):
                raise ValueError("invalid capture direction")
            lines.append(
                json.dumps({"dir": record["dir"], "data": anonymizer.message(record["data"])})
            )
        output = "".join(line + "\n" for line in lines)
    else:
        message = json.loads(raw)
        anonymizer.learn_names(message)
        output = json.dumps(anonymizer.message(message), indent=2, ensure_ascii=False) + "\n"
    if len(argv) == 3:
        Path(argv[2]).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main(sys.argv))
    except ValueError, KeyError, TypeError, AttributeError:
        sys.exit("Unsupported or malformed capture; no fixture written.")
