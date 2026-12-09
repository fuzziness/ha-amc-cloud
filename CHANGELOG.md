# Changelog

All notable changes are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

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
