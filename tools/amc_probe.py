"""Talk to a real central through the AMC cloud, for protocol work.

Credentials come from environment variables, or from a ``.env`` file in the
repository root (git-ignored): AMC_EMAIL, AMC_PASSWORD, AMC_CENTRAL_ID,
AMC_CENTRAL_USERNAME, AMC_CENTRAL_PASSWORD. Missing passwords are asked.

    python tools/amc_probe.py snapshot           # print the state and exit
    python tools/amc_probe.py listen             # print every change until Ctrl-C
    python tools/amc_probe.py arm group_0 --allow-commands
    python tools/amc_probe.py disarm central --allow-commands

Raw recording is off unless --capture is requested. Treat capture files as secrets.
Commands that change the state of the alarm need --allow-commands.
"""

from __future__ import annotations

import argparse
import asyncio
from collections.abc import Callable, Iterator
from contextlib import AsyncExitStack, contextmanager
from datetime import UTC, datetime
import getpass
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any
from uuid import uuid4

import aiohttp

ROOT = Path(__file__).resolve().parent.parent
# Import the client package on its own, without loading the HA integration.
sys.path.insert(0, str(ROOT / "custom_components" / "amc_cloud"))

from client import (  # noqa: E402
    WHOLE_CENTRAL,
    AmcCloudClient,
    AmcError,
    CentralCredentials,
    CentralSnapshot,
    PartitionRef,
    Target,
    UnsupportedProtocolError,
)


def load_env() -> None:
    env_file = ROOT / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.strip().partition("=")
        if sep and not key.startswith("#"):
            os.environ.setdefault(key.strip(), value.strip().strip("\"'"))


def setting(name: str, secret: bool = False) -> str:
    value = os.environ.get(name)
    if value:
        return value
    prompt = f"{name}: "
    return getpass.getpass(prompt) if secret else input(prompt)


def parse_target(value: str) -> Target:
    return WHOLE_CENTRAL if value == "central" else PartitionRef.from_key(value)


@contextmanager
def capture(folder: Path) -> Iterator[Callable[[str, dict[str, Any]], None]]:
    folder.mkdir(mode=0o700, exist_ok=True)
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fchmod(directory, 0o700)
        name = f"{uuid4().hex}.jsonl"
        descriptor = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=directory)
    finally:
        os.close(directory)
    with os.fdopen(descriptor, "w", encoding="utf-8") as stream:
        print(f"Recording private raw traffic to {folder / name}")

        def record(direction: str, message: dict[str, Any]) -> None:
            row = {"t": datetime.now(UTC).isoformat(), "dir": direction, "data": message}
            stream.write(json.dumps(row, ensure_ascii=False) + "\n")
            stream.flush()

        yield record


def show(snapshot: CentralSnapshot | None) -> None:
    if snapshot is None:
        print("(no state yet)")
        return
    print(
        f"Model {snapshot.model}, firmware {snapshot.firmware}, "
        f"protocol v{snapshot.protocol_version}"
    )
    for p in snapshot.partitions:
        print(f"  {p.key:<8} {p.arm_state:<10} alarm={p.alarm} fault={p.fault} ready={p.ready}")
    for z in snapshot.zones:
        print(
            f"  zone_{z.index:<3} open={z.open} alarm={z.alarm} "
            f"fault={z.fault} bypassed={z.bypassed} armed={z.armed}"
        )
    for s in snapshot.system:
        print(f"  sys_{s.index:<4} {s.kind:<13} fault={s.fault} level={s.level}")


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("action", choices=["snapshot", "listen", "arm", "disarm"])
    parser.add_argument("target", nargs="?", help="group_N, area_N or central")
    parser.add_argument("--allow-commands", action="store_true")
    parser.add_argument("--debug", action="store_true")
    parser.add_argument("--capture", action="store_true", help="save raw traffic including secrets")
    parser.add_argument("--dump", action="store_true", help="print anonymous snapshot data as JSON")
    args = parser.parse_args()
    logging.basicConfig(level=logging.DEBUG if args.debug else logging.INFO)

    if args.action in ("arm", "disarm"):
        if not args.allow_commands:
            parser.error(f"{args.action} changes the alarm state: add --allow-commands")
        if not args.target:
            parser.error("a target is needed: group_N, area_N or central")

    load_env()
    central = CentralCredentials(
        central_id=setting("AMC_CENTRAL_ID"),
        username=setting("AMC_CENTRAL_USERNAME"),
        password=setting("AMC_CENTRAL_PASSWORD", secret=True),
    )
    async with AsyncExitStack() as stack:
        websession = await stack.enter_async_context(aiohttp.ClientSession())
        recorder = stack.enter_context(capture(ROOT / "captures")) if args.capture else None
        client = AmcCloudClient(
            websession,
            setting("AMC_EMAIL"),
            setting("AMC_PASSWORD", secret=True),
            central,
            trace=recorder,
        )
        try:
            snapshot = await client.connect()
        except UnsupportedProtocolError as err:
            print(f"{err}. See CONTRIBUTING.md for compatibility reports.")
            return 1
        except AmcError as err:
            print(f"{type(err).__name__}: {err}")
            return 1
        show(snapshot)
        if args.dump:
            data = snapshot.as_dict()
            del data["name"], data["central_id"]
            for section in ("partitions", "zones", "system"):
                for item in data[section]:
                    del item["name"]
            print(json.dumps(data, indent=2, default=str))
        if args.action == "snapshot":
            await client.close()
            return 0
        if args.action in ("arm", "disarm"):
            target = parse_target(args.target)
            await (client.arm(target) if args.action == "arm" else client.disarm(target))
            print(f"{args.action} {args.target} sent; listening for changes (Ctrl-C to stop)")
        client.add_listener(lambda: show(client.snapshot))
        try:
            await client.run()
        finally:
            await client.close()
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        raise SystemExit(0) from None
