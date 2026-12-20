<!-- ha-marketplace:exclude-start -->
# <img src="custom_components/amc_cloud/brand/icon.png" width="32" alt=""> AMC Cloud for Home Assistant
<!-- ha-marketplace:exclude-end -->

<p>
  <a href="docs/images/alarm-panel-en.png"><img src="docs/images/alarm-panel-en.png" width="360" align="top" alt="House alarm disarmed and cloud connected. The activity shows the alarm armed in night mode and later disarmed."></a>
  <a href="docs/images/zones-en.png"><img src="docs/images/zones-en.png" width="360" align="top" alt="Zones and panel diagnostics. The activity shows the front door opening and closing, followed by the study window opening."></a>
</p>

<!-- ha-marketplace:exclude-start -->
[![Add to Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration) · *[Leggi in italiano](README.md)*
<!-- ha-marketplace:exclude-end -->

Control AMC Elettronica alarm centrals from Home Assistant through the AMC cloud:
the same service the **AMC Plus** app uses. Changes are pushed by the cloud, so
Home Assistant knows about them right away, without polling.

In the example dashboard, the house alarm was armed in night mode and
disarmed in the morning. Shortly afterwards, the front door opened and
closed, then the study window opened.
[Add activity to your dashboard](#event-history).

> **Important:** this is an unofficial project, not affiliated with or
> endorsed by AMC Elettronica; trademarks and logos belong to their owners. It
> relies on an undocumented cloud protocol that may change at any time. Test it
> before you rely on it for the security of your home.

## Compatible centrals

The integration talks to the AMC cloud like the AMC Plus app, so it can only
handle centrals that AMC connects to the cloud, through an IP or GPRS module.
Among those, what matters is the **protocol version** the central reports to the
cloud: this integration implements **version 1**. AMC does not publish which
models and firmware use each version; setup reads it and, if it is not
supported, stops with a clear message without creating anything.

| Series | Models | Firmware | AMC documentation | Support |
|---|---|---|---|---|
| X | X412 | 3.73 | remote management through the cloud with IP or GPRS module and app [1] [2] | ✅ Tested (protocol 1) |
| X | X412, X824, X864 | 3.72, 3.73 | same series and firmware as the tested X412 [1] [3] | 🟡 Should work, not tested |
| K | K4, K8, K8 plus | 1.77 | same manual and cloud account as the X series [2] [6]; not in the AMC Plus catalogues [4] | 🟡 Should work, not tested |
| K V | K V series | 2.0, 2.1, 2.30, 2.40 | V generation of the K series: IP-1 W from 2.1, IP-1V module on 2.40 only [6] | ❔ Unknown: may use another protocol version |
| X64, XR800 | X64-2E8, X64-3E8, XR800 | | compatible with the AMC Plus app [4] | ❔ Unknown |
| X V | X412V, X824V, X864V | 4.0, 4.10, 4.30, 4.40 | later generation: AMC Plus+ app with video verification, IP-1 and IP-1 W modules from version 6.03 [1] [3] [5] [6] | ❔ Unknown: may use another protocol version |
| XR800 V | XR800 V | | AMC Plus+ app [5] | ❔ Unknown |
| C GSM/plus | C24 GSM/plus, C64 GSM/plus | | the catalogues list no app management [4] | ❌ Probably cannot reach the AMC cloud |

Sources, AMC Elettronica documents (in Italian unless noted):

1. *Compatibilità accessori centrali Serie X* (23/01/2020 and 03/11/2020): X
   series with firmware v3.72 and v3.73, X V series with v4.0 and v4.1.
2. X and K series installation manual (v1.72, Downloads on the
   [AMC X 824 V product page](https://www.amcelettronica.com/it/prodotti/dettaglio/centrale-allarme_x-824-v)):
   IP1 and XGPRS modules for the AMC cloud, *Account Cloud* menu (User Name,
   Password, UID code), app management. See also the
   [K and X series user manual](https://www.amcelettronica.com/it/prodotti/download/centrale-allarme_x-412-v/SerieKX-Utente-v1.1-IT.pdf).
3. *Price list, September 2019* and *Serie X – Serie X V* data sheet (2020):
   centrals "telegestibili via Cloud tramite IP e GPRS/3G + APP", the V ones
   "con videoverifica".
4. 2019 and 2020 catalogues, AMC PLUS app page: "Funziona con le centrali
   d'allarme AMC Serie X, X64, XR800". See also the AMC pages for
   [X64 (English)](https://www.amcelettronica.com/en/products/detail/x64-x64-v_hybrid-control-panel),
   [XR800](https://www.amcelettronica.com/it/prodotti/dettaglio/xr800-xr800-v)
   and [C24 and C64 GSM/plus software](https://www.amcelettronica.com/it/prodotti/dettaglio/soft-v140build254).
5. 2021 intrusion catalogue: X V and XR800 V series with the AMCPlus+ app and
   the IP-1 W module. See also the [X V series data sheet](https://www.amcelettronica.com/it/prodotti/download/centrale-allarme_x-412-v/2501-SerieX-IT.pdf).
6. Compatibility matrices from the AMC technical area (in English): *Serie
   X_VITA* (updated 1 April 2025), with the X V series at firmware 4.0, 4.10,
   4.30 and 4.40; *K Series* (updated 1 December 2024), with the K series at
   firmware 1.77 and the K V series at 2.0, 2.1, 2.30 and 2.40. The X series
   with firmware 3.x is no longer listed: 3.73 is its last documented version.

Did you try your central? Please
[report it](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
whatever the result: that is how a model moves from 🟡 or ❔ to ✅.

## What you get

| Entity | What it shows or does |
|---|---|
| Alarm panel of the central | Home Assistant's arming modes (away, home, night), each linked to the groups and areas of your central that you choose; disarm |
| Alarm panel per group and area | Arm and disarm each partition on its own |
| Zone (one device per zone) | Open or motion, alarm, bypassed |
| Central diagnostics | Mains power, panel and line tamper, phone line, peripherals, connections, wireless, battery and GSM signal |
| Cloud connection | On while the central is reachable through the cloud; useful for alerts |

The main sensor of each zone is an *opening* sensor: for motion detectors you
can change it to *motion* in the entity settings ("Show as").

## Installation

Requires Home Assistant 2026.11 or later.

1. In Home Assistant, open **Settings → Marketplace** and search for **AMC Cloud**.
2. Install **AMC Cloud** and restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and search for
   **AMC Cloud**.

## Configuration

You need two sets of data, the same the AMC Plus app uses:

1. **AMC cloud account**: the email and password you sign in to the app with.
2. **Cloud account of the central**: **UID code**, **User Name** and
   **Password**. The keypad shows them in *Utente → Parametri di rete →
   Account Cloud* (they are what you entered in the app when adding the
   central).

The central needs its IP or GPRS module and the *Abilita servizio Cloud*
parameter on. According to the manual, with *Telegestione* set to 2 (remote
programming) the app is inactive: most likely this integration too, since it
uses the same channel.

### Update zones after changing the central

Existing sensors update their state automatically. If you add a zone on the
central, go to **Settings → Devices & services → AMC Cloud**, open the **⋮**
menu next to your central and select **Reload**. The integration uses your
saved credentials to read the zone list again and create the new entities.
Entities you disabled in Home Assistant stay disabled.

### Options

| Option | Effect |
|---|---|
| Code | If set, Home Assistant asks for it before disarming. Leave empty for no code. |
| Ask the code to arm too | If off, the code is needed only to disarm. |
| Groups and areas for "Away", "Home", "Night" | Which groups and areas of your central each mode of the central panel arms: see below. |
| Disconnection grace period | How long to show the last known state while reconnecting. The default is 12 seconds, adjustable from 0 to 300. Set to 0 to make entities unavailable immediately. |

#### The modes of the central panel

Groups and areas are the ones programmed in your central, with the names and
zones chosen by whoever installed it: every system has its own. Home Assistant,
instead, gives an alarm panel three standard arming modes: *away*, *home* and
*night*. In the options you choose which of your groups and areas each mode
arms; for example, "Away" can arm the group covering the whole system and
"Night" the one that leaves free the zones where people move at night. A mode
with no groups or areas is not shown. Until you choose, "Away" arms the first
group programmed in the central and the other two modes are not shown.

The state of the panel follows the same choice: it shows a mode as armed when
all the groups and areas linked to it are armed, and *armed custom bypass* when
another combination is armed. Disarming it disarms every armed group and area.
Each group and area also has a panel of its own, to arm them one at a time.

### Event history

After setup, the activity shows the panel and zone state changes saved by
Home Assistant’s **Recorder**. To recreate the screenshots, edit your dashboard
and add two **Activity** cards.

- For **Alarm activity**, select the central’s alarm panel. To see *night* mode
  in the activity as shown, first map the mode to your groups or areas in the
  AMC Cloud options.
- For **Zone activity**, select the opening or motion sensors for the zones
  you want to follow. The example uses the front door, study window and hallway.

Set both cards to show the last **24 hours**. The newest entries appear first.
[Activity card documentation](https://www.home-assistant.io/dashboards/logbook/).

## Security

With this integration, anyone or anything that controls your Home Assistant can
arm and disarm the alarm: users, automations, access tokens, voice assistants.

- Set a **code** in the options: Home Assistant asks for it every time you
  disarm.
- Do not expose the alarm panels to Assist and conversation agents unless you
  really need to.
- Consider a notification on every disarm.
- The code and the credentials are stored in the Home Assistant configuration
  and its backups: protect both.

## How it works

The integration keeps one WebSocket connection per central open to the AMC
cloud, logs in with your account and receives every change as it happens. Every
10 minutes it reloads the whole state anyway, to be safe. If the connection
drops it tries to reconnect immediately, then waits longer after each failed
attempt. If the cloud rejects the credentials it asks you to sign in again.

The **Cloud connection** sensor switches off immediately. By default, panels
and other sensors show the last known state for up to 12 seconds from the
first disconnect, then become unavailable. If the cloud reports the central
offline or sends invalid state, they become unavailable immediately. Updates
and commands resume only after the integration receives the full state.
Commands requested while disconnected are never queued.

Protocol details are in [docs/protocol.md](docs/protocol.md).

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

This project is independent and **is not affiliated with, connected to,
sponsored or endorsed by AMC Elettronica in any way**. AMC, AMC Plus and their
logos are trademarks of their owners, used only to say which products the
integration works with.
