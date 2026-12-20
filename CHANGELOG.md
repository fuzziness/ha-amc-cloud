# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.4.0] - 2026-12-20

### Changed

- Cloud connection switches off immediately on disconnect. Other entities
  retain their last known state for up to 12 seconds by default, configurable
  in the integration options. Brief drops no longer trigger availability
  warnings. Commands stay blocked until a full state arrives.
- Entities now subscribe directly to client updates. Setup, reauthentication
  and reconfiguration share the same central validation.

### Fixed

- Respect the 10-minute login cooldown when the cloud rate limits a login
  during a state refresh.
- Reject invalid array positions at every level of a patch and request a
  full state instead of updating the wrong entry.

## [0.3.2] - 2026-12-20

### Changed

- Document how to find AMC Cloud in the Marketplace and reload the integration
  to discover zones added on the central.

## [0.3.1] - 2026-12-18

### Fixed

- The AMC client uses aiohttp's public redirect signal to stop a redirected
  WebSocket handshake before contacting the destination or sending a login.

### Changed

- Both READMEs show the alarm panel, zones and activity history, with instructions
  for adding the activity cards to a Home Assistant dashboard.

## [0.3.0] - 2026-12-10

### Security

- With a central that checks a user PIN, a code stored in the options no
  longer disarms silently: Home Assistant asks for it before disarming (and
  before arming, unless that option is off), then sends it to the central.
  Centrals on protocol version 1 need no PIN and are not affected.

### Changed

- README: a Security section; the icon, the My Home Assistant button and the
  language link are hidden in the Marketplace, which shows its own.

## [0.2.0] - 2026-12-09

### Changed

- Compatibility table: firmware of the X V (4.0–4.40), K (1.77) and K V
  (2.0–2.40) series, from AMC's 2024–2025 compatibility matrices.
- Protocol notes cover versions 1 to 4 as the AMC Plus 3.2.0 app handles them:
  account messages, pushes, the central document, central users and their
  codes, and the commands of each version.
- GSM signal and battery levels round down, as in the AMC Plus app.
- Diagnostics contain only a technical summary: model, firmware, protocol
  version, availability and how many partitions, zones and system entries the
  central has. Bug reports ask for these instead of full diagnostics.
- `tools/amc_probe.py` records raw traffic only with `--capture`, in a private
  file.
- CI: actions pinned to a commit; only the job that uploads the release zip can
  write to the repository.

### Fixed

- A state that cannot be read (groups or areas missing or malformed) no longer
  replaces the last good one: the central becomes unavailable and the full state
  is reloaded.
- A malformed `amcProtoVer` is rejected instead of being read as version 1.
- `tools/anonymize.py` refuses messages, fields and patch paths it does not
  know instead of exporting them, and drops capture timestamps, free text and
  camera data.
- `tools/anonymize.py` replaces the codes of central users also where they are
  keys of section 7 (and in patch paths), and no longer puts them in the
  replacement names of users.

### Security

- A redirected WebSocket handshake is refused before any credentials are sent.
- Logs no longer contain error texts from the cloud or the name of the central;
  messages with unknown commands are ignored.

## [0.1.3] - 2026-12-09

### Changed

- Setup asks for the central's *Account Cloud* with AMC's own names (UID code,
  User Name, Password) and says where the keypad shows them.
- Compatibility table and protocol notes cite AMC documents: compatibility
  tables (firmware 3.72/3.73 for the X series, 4.0/4.1 for the X V series),
  price list, data sheets, catalogues and the K-X manual.
- Troubleshooting covers the cloud service and remote programming settings of
  the central.
- The options explain that groups and areas are the ones programmed in each
  central, and that away, home and night are Home Assistant's arming modes.
- README: clearer statement that the project is not affiliated with AMC
  Elettronica; no English labels in the Italian version.

## [0.1.2] - 2026-12-09

### Fixed

- Arming and disarming did nothing: the commands sent `1` and `null`, which the
  AMC cloud ignores. They now send `true` and `false` (tested on an X412/3.73).
- State messages from the cloud are applied in the order they arrive, so a
  reply can no longer overwrite a newer push.
- A summary reply can no longer set up the entities, and a full-state push
  restores availability without waiting for the next reload.
- `tools/anonymize.py` redacts sensitive fields whatever their value type.

### Changed

- Debug logs show only the names of the commands, never their content.
- Zones are looked up by index; partition membership parsing is simpler.

## [0.1.1] - 2026-12-09

### Changed

- AMC Elettronica brand images (icon from the AMC Plus app, logo from the AMC
  catalogue), with dark variants.
- README in Italian first, English in `README.en.md`.
- Compatibility table based on AMC documentation only.
- Protocol notes tell apart what is confirmed, what comes from the app code and
  what third parties report.

## [0.1.0] - 2026-12-09

### Added

- First version: AMC cloud client with protocol version 1 (X412/3.73).
- Alarm panel for the central (away, home, night mapped to groups and areas) and
  for each group and area.
- Zones as child devices: open, alarm, fault, bypassed.
- System status: mains power, tampers, phone line, peripherals, connections,
  wireless, battery, GSM signal; cloud connection sensor.
- Config flow with reauthentication and reconfiguration; options for codes and
  arming modes.
- Redacted diagnostics.
- English and Italian translations.
