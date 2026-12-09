<p align="center"><img src="docs/assets/icon.svg" width="96" alt=""></p>

# AMC Cloud for Home Assistant

[![Add to Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration)

*[Leggi in italiano](README.it.md)*

Control AMC Elettronica alarm centrals from Home Assistant through the AMC cloud:
the same service the **AMC Plus** app uses. Changes are pushed by the cloud, so
Home Assistant knows about them right away, without polling.

> [!IMPORTANT]
> This is an unofficial project, not affiliated with or endorsed by AMC
> Elettronica. It relies on an undocumented cloud protocol that may change at any
> time. Test it before you rely on it for the security of your home.

## Supported centrals

What matters is the **protocol version** the central reports to the cloud, not
the model: this integration implements **version 1**. During setup it reads the
version, and if it is not supported it stops with a clear message, without
creating anything.

| Central | Firmware | Protocol | Support |
|---|---|---|---|
| X412 | 3.73 | 1 | ✅ Tested |
| X824, X864 (also P and M versions) | 3.x | 1 | 🟡 Should work, not tested: same series and firmware as the X412; the X824 with 3.73 is reported as protocol 1 |
| X824V, X864V, X64V | 4.x | 2 | ❌ Not yet: protocol 2 needs a central user PIN ([help add it](CONTRIBUTING.md#adding-a-protocol-version)) |
| X864 | 4.10 | probably 2 | ❌ Probably not yet: same firmware as the V models |
| K4, K8 | 1.77 | unknown | ❔ Unknown: setup tells you |
| KV, XV, CX (C24PLUS, C64) | | unknown | ❔ Unknown: setup tells you |

Protocol versions and firmware come from field reports collected by
[vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm). Did you try your
central? Please [report it](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
whatever the result.

## What you get

| Entity | What it shows or does |
|---|---|
| Alarm panel of the central | Arm away, home and night, each mapped to the groups or areas you choose; disarm |
| Alarm panel per group and area | Arm and disarm each partition on its own |
| Zone (one device per zone) | Open, alarm, fault, bypassed |
| Central diagnostics | Mains power, panel and line tamper, phone line, peripherals, connections, wireless, battery and GSM signal |
| Cloud connection | On while the central is reachable through the cloud; useful for alerts |

## Installation

Requires Home Assistant 2026.11 or later.

1. Click the button above, or in Home Assistant open **Settings → Marketplace**,
   choose **Custom repositories** and add `https://github.com/fuzziness/ha-amc-cloud`
   as an integration.
2. Install **AMC Cloud** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and search for
   **AMC Cloud**.

## Configuration

You need the data you entered in the AMC Plus app:

1. **AMC cloud account**: email and password.
2. **Central**: the 32-character central ID, and the username and password of a
   central user allowed to use the app.

### Options

| Option | Effect |
|---|---|
| Code | If set, Home Assistant asks for it before disarming. Leave empty for no code. |
| Ask the code to arm too | If off, the code is needed only to disarm. |
| Away / Home / Night arms | Which groups or areas each mode of the central panel arms. By default "away" arms the first group; empty modes are hidden. |

The central panel shows *armed away*, *home* or *night* when all the groups or
areas of that mode are armed, and *armed custom bypass* when some are armed in
another combination. Disarming it disarms every armed group and area.

## How it works

The integration keeps one WebSocket connection per central open to the AMC
cloud, logs in with your account and receives every change as a patch of the
central's state. Every 10 minutes it reloads the whole state anyway, in case a
patch got lost. If the connection drops it reconnects with increasing delays;
if the cloud rejects the credentials it asks you to sign in again.

## Troubleshooting and removal

See [docs/troubleshooting.md](docs/troubleshooting.md). To remove the
integration, delete it from **Settings → Devices & services**, then uninstall it
from the Marketplace.

## Contributing

Bug reports, compatibility reports and pull requests are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md). Adding support for another protocol version
is described there step by step. How the protocol works is in
[docs/protocol.md](docs/protocol.md).

## Credits

- [vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm) and its
  contributors, whose field experience with the AMC cloud (rate limits,
  transient errors, patch format, compatibility reports) shaped the client.

## License

[MIT](LICENSE)
