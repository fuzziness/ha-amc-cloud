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
                    if isinstance(item, dict) and item.get("name"):
                        self.names.setdefault(
                            str(item["name"]).strip(), f"{label} {item.get('index')}"
                        )
                users = section.get("users")
                if isinstance(users, dict):
                    for key, user in users.items():
                        if isinstance(user, dict) and user.get("name"):
                            self.names.setdefault(str(user["name"]).strip(), f"User {key}")

    def text(self, value: str) -> str:
        # Longest names first, so "Hall" does not break "Hall window".
        for original in sorted(self.names, key=len, reverse=True):
            if original and original in value:
                value = value.replace(original, self.names[original])
        return value

    def rewrite(self, value: Any, key: str | None = None) -> Any:
        if isinstance(value, dict):
            result: dict[str, Any] = {}
            for item_key, item in value.items():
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
        if key in REPLACEMENTS and isinstance(value, str):
            return REPLACEMENTS[key]
        if key == "realName" and isinstance(value, str):
            return "Home"
        if isinstance(value, str):
            if CENTRAL_ID.match(value):
                return self.central(value)
            if key == "path":
                return re.sub(r"[0-9A-Fa-f]{32}", lambda m: self.central(m.group(0)), value)
            if key == "name":
                return self.text(value)
        return value


def _centrals(message: Any) -> list[dict[str, Any]]:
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
        output = "".join(
            json.dumps({**record, "data": anonymizer.rewrite(record.get("data"))}) + "\n"
            for record in records
        )
    else:
        message = json.loads(raw)
        anonymizer.learn_names(message)
        output = json.dumps(anonymizer.rewrite(message), indent=2, ensure_ascii=False) + "\n"
    if len(argv) == 3:
        Path(argv[2]).write_text(output, encoding="utf-8")
    else:
        sys.stdout.write(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
