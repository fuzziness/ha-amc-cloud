# Contributing

Thanks for helping. Bug reports, compatibility reports for other centrals and
pull requests are all welcome.

## Never publish secrets

Live traffic contains your account email, the central ID, the central
credentials and the names of your zones. Before you paste anything into an
issue or commit a fixture:

- report the model, firmware and protocol version, not the full diagnostics, or
- run `python tools/anonymize.py <capture> <output>` and read the output.
  The tool refuses unknown formats rather than exporting them. It removes
  capture timestamps, free text and camera data; add verified, non-personal
  model and firmware information manually when needed for a fixture.

`captures/` and `.env` are git-ignored on purpose; keep live data there.

## Development setup

Requires Python 3.14.

```bash
python3.14 -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest          # tests: no network, a fake cloud runs on localhost
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/mypy            # strict, including tools and tests
```

## Layout

```
custom_components/amc_cloud/
  client/            async library, no Home Assistant imports (checked by a test)
    session.py       one WebSocket connection: login, requests, pushes
    client.py        AmcCloudClient: reconnection, resync, commands
    patch.py         JSON Patch with the AMC index rules
    models.py        domain model, the same for every protocol version
    protocols/       one adapter per protocol version (amcProtoVer)
  *.py               the Home Assistant integration, which only uses client/
tests/
  client/            library tests against tests/fake_cloud.py
  client/contract/   tests every protocol adapter must pass
  integration/       Home Assistant tests (real client, fake cloud)
  fixtures/v<N>/     anonymised documents per protocol version
tools/
  amc_probe.py       talk to a real central: snapshot, listen, arm, disarm
  anonymize.py       turn captures into publishable fixtures
```

## Talking to a real central

```bash
cp /dev/null .env   # then add AMC_EMAIL, AMC_PASSWORD, AMC_CENTRAL_ID,
                    # AMC_CENTRAL_USERNAME, AMC_CENTRAL_PASSWORD (git-ignored)
.venv/bin/python tools/amc_probe.py snapshot
.venv/bin/python tools/amc_probe.py listen     # open a door, watch the patches
.venv/bin/python tools/amc_probe.py arm group_1 --allow-commands
```

Raw recording is off by default. Add `--capture` only when collecting protocol
evidence: it writes credentials and activity to a private file in `captures/`.
Do not share that file. Commands that change the alarm state
require `--allow-commands`: agree with whoever lives in the house first.

## Adding a protocol version

The cloud session, the transport and the patch mechanism are shared. A protocol
version only describes how the central document is laid out and which fields a
command needs. To add version N:

1. **Capture** a full `getStates` and some patches with `tools/amc_probe.py listen --capture`
   (it already connects: the version check happens after loading the state, so
   `snapshot` will fail with "not supported" but the capture is written).
2. **Anonymise** it into `tests/fixtures/vN/get_states_full.json` with
   `tools/anonymize.py`, and review the result.
3. **Implement** `custom_components/amc_cloud/client/protocols/vN.py`: a class
   with `version`, `capabilities`, `parse()` and `set_state_fields()` (see
   `protocols/base.py` for the contract, `v1.py` for an example).
4. **Register** it in `protocols/__init__.py`.
5. **Run the tests**: the contract tests in `tests/client/contract/` pick the new
   version up automatically. Add version-specific tests like `test_v1.py`.
6. **Document** what you learned in `docs/protocol.md`, and add your central to
   the table in both READMEs (`README.md` in Italian, `README.en.md`).

If the version needs a user PIN, set `requires_user_pin=True` in its
capabilities: the options then ask for the central user number, and the panels
forward the code to the central instead of checking it locally. Versions 2 to 4
send the code as `userPIN` (a string) and the user number as `userIdx` (a
number).

What is already known about versions 2, 3 and 4 is in
[docs/protocol.md](docs/protocol.md#protocol-versions).

## Pull requests

- Keep `client/` free of Home Assistant imports.
- Add or update tests; keep ruff, mypy and pytest green.
- Update `CHANGELOG.md` under "Unreleased".
