# AGENTS.md

Instructions for coding agents working on this repository.

## Rules

- **No secrets, ever.** Never commit or print real emails, passwords, tokens,
  central IDs, central credentials, PINs or zone names. Live traffic lives in
  `captures/` (git-ignored); fixtures go through `tools/anonymize.py` and are
  reviewed before committing. `.env` is git-ignored.
- **Boundaries.** `custom_components/amc_cloud/client/` must not import Home
  Assistant; the integration must not import `client/protocols/v*.py` directly.
  `tests/test_boundaries.py` enforces both.
- **Protocol versions** are isolated in `client/protocols/`. Follow
  CONTRIBUTING.md, "Adding a protocol version".
- **Commands that change the alarm state** (`tools/amc_probe.py arm|disarm`)
  run only when the maintainer explicitly agrees, each time.
- Follow the current Home Assistant developer docs (2026.11+): `probatio`
  schemas, `async_setup_entry` returning `None`, `ChildDeviceInfo` for zones,
  `AlarmControlPanelState`. Check the installed `homeassistant` package before
  relying on memory.

## Checks before finishing

```bash
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/pytest
```

## Language

`README.md` is in Italian (the primary language for users), `README.en.md` is
its English version: change both together. Code, comments, the other docs and
commit messages are in English. User-facing strings exist in
`translations/en.json` (mirrored in `strings.json`) and `translations/it.json`:
change all three together.

## Sources

Claims about centrals, firmware and protocol versions need a source: AMC
documentation, the AMC Plus app code, or a capture from a real central. Reports
from other projects (e.g. vermut/ha_amc_alarm) are hints only and are marked as
unverified in docs/protocol.md.
