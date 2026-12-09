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
    "userPIN": "0000",
    "pin": "0000",
    "code": "0000",
    "regCode": "REG-CODE",
    "regUrl": "amcapp://registration?regCode=",
    "random": "000000",
    "deviceToken": "DEVICE-TOKEN",
    "surname": "Doe",
    # When alarms and faults happened says too much about a household.
    "serverDate": "Thu, 01 Jan 2026 00:00:00 GMT",
    "centralDate": "2026-01-01 00:00:00 +0000",
}
SECTION_LABELS = {0: "Group", 1: "Area", 2: "Zone", 3: "Output", 7: "User"}
COMMANDS = {"loginUser", "getStates", "setStates", "applyPatch", "checkCentrals"}
FIELDS = set(REPLACEMENTS) | {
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
    "filters",
    "generalStates",
    "group",
    "index",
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

    def central(self, value: str) -> str:
        if value not in self.centrals:
            n = len(self.centrals)
            self.centrals[value] = FAKE_CENTRAL if n == 0 else f"{n:032X}"
        return self.centrals[value]

    def learn_names(self, message: Any) -> None:
        """Collect names of sections 0-3 and users before rewriting texts."""
        for central in _centrals(message):
            for section in central.get("data") or []:
                if not isinstance(section, dict):
                    continue
                label = SECTION_LABELS.get(section.get("index"))
                if label is None:
                    continue
                for item in section.get("list") or []:
                    if (
                        isinstance(item, dict)
                        and item.get("name")
                        and type(item.get("index")) is int
                    ):
                        self.names.setdefault(
                            str(item["name"]).strip(), f"{label} {item.get('index')}"
                        )
                users = section.get("users")
                if isinstance(users, dict):
                    for key, user in users.items():
                        if (
                            key.isascii()
                            and key.isdecimal()
                            and isinstance(user, dict)
                            and user.get("name")
                        ):
                            self.names.setdefault(str(user["name"]).strip(), f"User {key}")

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
        if len(parts) < 4 or parts[:2] != ["", "centrals"] or not CENTRAL_ID.fullmatch(parts[2]):
            raise ValueError("unsupported patch path")
        for token in parts[3:]:
            if token not in FIELDS and not re.fullmatch(r"[0-9]+|-", token):
                raise ValueError("unknown patch field")
        if any(token in REPLACEMENTS for token in parts[3:-1]):
            raise ValueError("unsupported nested sensitive field")
        parts[2] = self.central(parts[2])
        result = {"op": operation["op"], "path": "/".join(parts)}
        if operation["op"] != "remove":
            result["value"] = self.rewrite(operation["value"], parts[-1])
        return result

    def rewrite(self, value: Any, key: str | None = None) -> Any:
        if key in REPLACEMENTS and value is not None:
            return REPLACEMENTS[key]
        if key == "patch":
            if not isinstance(value, list):
                raise ValueError("unsupported patch")
            return [self.patch(operation) for operation in value]
        if key == "name":
            return self.names.get(str(value).strip(), "Entry")
        if key == "realName":
            return "Home"
        if key in ("videos", "ipCameras"):
            return []
        if key in ("message", "userState"):
            return "redacted"
        if key == "centralID":
            if not isinstance(value, str) or not CENTRAL_ID.fullmatch(value):
                raise ValueError("invalid central id")
            return self.central(value)
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for item_key, item in value.items():
                if not (
                    item_key in FIELDS
                    or (key == "centrals" and CENTRAL_ID.fullmatch(item_key))
                    or (key == "users" and re.fullmatch(r"[0-9]+", item_key))
                ):
                    raise ValueError("unrecognized cloud field")
                new_key = (
                    self.central(item_key)
                    if isinstance(item_key, str) and CENTRAL_ID.match(item_key)
                    else item_key
                )
                result[new_key] = self.rewrite(item, item_key)
            if key == "user" and "name" in result:
                result["name"] = "Jane"
            return result
        if isinstance(value, list):
            return [self.rewrite(item, key) for item in value]
        if isinstance(value, str):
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
        return value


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
