<p align="center"><img src="custom_components/amc_cloud/brand/icon.png" width="96" alt=""></p>

# AMC Cloud for Home Assistant

[![Add to Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration)

*[Leggi in italiano](README.md)*

Control AMC Elettronica alarm centrals from Home Assistant through the AMC cloud:
the same service the **AMC Plus** app uses. Changes are pushed by the cloud, so
Home Assistant knows about them right away, without polling.

> [!IMPORTANT]
> This is an unofficial project, not affiliated with or endorsed by AMC
> Elettronica; trademarks and logos belong to their owners. It relies on an
> undocumented cloud protocol that may change at any time. Test it before you
> rely on it for the security of your home.

## Compatible centrals

The integration talks to the AMC cloud like the AMC Plus app, so it can only
handle centrals that AMC connects to the app, through an IP or GPRS module.
Among those, what matters is the **protocol version** the central reports to the
cloud: this integration implements **version 1**. AMC does not publish which
models and firmware use each version; setup reads it and, if it is not
supported, stops with a clear message without creating anything.

| Series | Models | AMC documentation | Support |
|---|---|---|---|
| X | X412 | remote management by app with IP or GPRS module [1] | ✅ Tested (firmware 3.73, protocol 1) |
| X | X824, X864 | same manual and platform as the X412 [1] | 🟡 Should work, not tested |
| K | K4, K8, K8 plus | same manual as the X series, remote management by app [1] | 🟡 Should work, not tested |
| X64, XR800 | X64, XR800 | compatible with the AMC Plus app [2] | ❔ Unknown |
| X V, XR800 V | X824V, X864V, XR800 V | AMC Plus+ app with video verification, later generation [3] | ❔ Unknown: may use another protocol version |
| C GSM/plus | C24 GSM/plus, C64 GSM/plus | the catalogue lists no app management [2] | ❌ Probably cannot reach the AMC cloud |

Sources, AMC Elettronica documents (in Italian):

1. [Installation manual, X series – K series](https://ctstecnologie.it/wp-content/uploads/2019/10/Manuale-di-installazione-X412.pdf)
   (K-X series IT v1.72), feature table: "gestione remota IP-GPRS: Software o
   Apps (Apple – Android)".
2. [2019 catalogue](https://ctstecnologie.it/wp-content/uploads/2019/10/Catalogo-AMC.pdf),
   AMC PLUS app page: "Funziona con le centrali d'allarme AMC Serie X, X64, XR800".
3. [2021 intrusion catalogue](https://ctstecnologie.it/wp-content/uploads/2021/11/CTStecnologie_AMC-Catalogo_Antintrusione.pdf):
   X V and XR800 V series with the AMCPlus+ app and the IP-1 W module.

Did you try your central? Please
[report it](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
whatever the result: that is how a model moves from 🟡 or ❔ to ✅.

## What you get

| Entity | What it shows or does |
|---|---|
| Alarm panel of the central | Arm away, home and night, each mapped to the groups or areas you choose; disarm |
| Alarm panel per group and area | Arm and disarm each partition on its own |
| Zone (one device per zone) | Open or motion, alarm, bypassed |
| Central diagnostics | Mains power, panel and line tamper, phone line, peripherals, connections, wireless, battery and GSM signal |
| Cloud connection | On while the central is reachable through the cloud; useful for alerts |

The main sensor of each zone is an *opening* sensor: for motion detectors you
can change it to *motion* in the entity settings ("Show as").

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
cloud, logs in with your account and receives every change as it happens. Every
10 minutes it reloads the whole state anyway, to be safe. If the connection
drops it reconnects with increasing delays; if the cloud rejects the credentials
it asks you to sign in again. Protocol details are in
[docs/protocol.md](docs/protocol.md).

## Troubleshooting and removal

See [docs/troubleshooting.md](docs/troubleshooting.md). To remove the
integration, delete it from **Settings → Devices & services**, then uninstall it
from the Marketplace.

## Contributing

Bug reports, compatibility reports and pull requests are welcome; see
[CONTRIBUTING.md](CONTRIBUTING.md). Adding support for another protocol version
is described there step by step.

## Credits

[vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm), another
integration for the same cloud: the problems reported by its users (login rate
limits, transient errors) guided the robustness of the client.

## License

[MIT](LICENSE)
