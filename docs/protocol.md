# The AMC cloud protocol

What this integration knows about the protocol between the **AMC Plus** app,
the AMC cloud and the central, and how much of it is confirmed. AMC documents
the panels and the app, not the protocol: everything here comes from

- AMC technical documentation: installation manual *K-X series IT v1.72*, the
  *Compatibilità accessori centrali Serie X* tables (2020), price lists and
  catalogues (2019–2021);
- the code of the AMC Plus Android app (versions 2.2.4, 3.0.4 and 3.2.0), read
  to understand which messages it sends and how it uses the replies;
- traffic recorded with `tools/amc_probe.py` on an X412 central, firmware 3.73;
- reports of another integration for the same cloud,
  [vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm), used only as
  hints: nothing from there counts as confirmed.

The app code shows what the app sends and how it reads the answers, not what
the cloud or the central do with them. Where a capture and the app disagree,
the capture wins.

Markers: ✅ confirmed on a real central · 📄 stated in AMC documentation ·
📱 read in the code of the AMC Plus app (3.2.0 unless noted) · ⚠️ reported by
third parties, not verified (the client handles it defensively) · 🔎 inferred,
not observed · ❓ unknown or hypothesis.

## Architecture

```
AMC Plus app ──WebSocket, JSON──► AMC cloud ◄──SSL, IP1 or XGPRS module── central
```

- The app talks only to the cloud, never to the central 📱. IP cameras are
  opened directly on the local network, outside this protocol 📱.
- The central keeps its own connection to the cloud through the IP1 or XGPRS
  module 📄. That link is visible neither from the app nor from the client:
  how the cloud passes a command on to the central is unknown ❓.
- The protocol version belongs to the central, not to the connection: the
  cloud reports it in every central document (`amcProtoVer`) ✅ 📱.

## Transport

| | |
|---|---|
| Endpoint | `wss://service.amc-cloud.com/ws/client` ✅; the app can also use `wss://service-test.amc-cloud.com/ws/client` 📱 |
| Framing | one JSON object per text frame; requests and replies share the `command` field, there is no request id ✅ |
| Keep-alive | the app sends a WebSocket **ping frame** every 50 s 📱; idle sessions are dropped after about a minute ✅ |
| Session | a login token is valid only on the connection that obtained it ⚠️; the app logs in again whenever it opens a new socket 📱 |
| Order | account messages (login, registration, password) go out as soon as the socket is open; every other message only after a successful login 📱 |

`sonIDs` (see [Membership](#membership)) are bit masks, and the app reads them
as integers of arbitrary size 📱: with more than 53 children they would exceed
2^53 🔎. A client must not turn them into floating-point numbers.

### Connection loss

The grace period is a local display policy. After a disconnect the client
discards the patch base, blocks commands and keeps the last snapshot for up
to 12 seconds by default. The first attempt is immediate. If it fails quickly,
there is time for a retry after roughly 5 seconds. Only a valid
full state on the new session ends the outage successfully. A failed retry
never moves the deadline.

⚠️ **Unverified third-party reference.** [vermut/ha_amc_alarm's client](https://github.com/vermut/ha_amc_alarm/blob/718bb597f49e5e9891f6c04a6ee4d5537aae1140/custom_components/amc_alarm/amc_alarm_api/api.py)
uses a 5-second offline delay, a 30-second heartbeat with autoping, staged
retries up to 600 seconds and a 600-second minimum for throttling or a
transient central login rejection. These are implementation choices.
This client keeps its 50-second heartbeat and existing retry intervals.

## Account messages

They involve no central. The integration uses only `loginUser`.

### `loginUser`

```json
{"command": "loginUser", "data": {"email": "…", "password": "…"}}
```

The password is sent as typed, with no hashing ✅ 📱. Reply: `status` is
`Logged` on success, with the session token in `user.token` ✅. Other statuses:
`Wrong password` ✅ (the email exists); `Not confirmed` (account not activated
yet) 📱; `User not found` ⚠️ and `too many requests` ⚠️ (rate limiting: the
client waits 10 minutes before trying again).

### Other account messages 📱

| Command | Request | Reply |
|---|---|---|
| `registerUser` | `"data": {"email", "password", "name", "surname", "regUrl": "amcapp://registration?regCode="}` | `status` `sent mail` |
| `confirmUser` | `"data": base64("email64=" + base64(email) + "&random=" + code)` | `status` `Confirmed` |
| `userPasswordReset` | `"data": {"email"}` | `status` `sent mail` |
| `userPasswordUpdate` | `"data": base64("email64=" + base64(email) + "&new_password=" + password + "&random=" + code)` | `status` `password updated` |
| `deleteUser` | `"email"` and `"token"` at the top level | `deleted` true |

### Push notification tokens 📱

```json
{"command": "registerDeviceToken", "token": "…",
 "centralID": "…", "centralUsername": "…", "centralPassword": "…",
 "deviceToken": "<FCM token>", "deviceInfo": "android", "appName": "amcplus"}
```

The app registers the phone for a central after every full `getStates` reply
for that central. `deviceInfo` is `android` or `ios`; `unregisterDeviceToken`
has the same fields without it. Notifications reach the phone through Firebase,
not over the WebSocket 🔎. The integration registers nothing.

## `getStates`

```json
{
  "command": "getStates",
  "token": "…",
  "layout": null,
  "centrals": [{"centralID": "…", "centralUsername": "…", "centralPassword": "…"}]
}
```

The three central fields are the central's *Account Cloud*, which the keypad
shows in *Utente → Parametri di rete → Account Cloud* 📄: `centralID` is the
**UID code** (32 hexadecimal characters ✅), `centralUsername` and
`centralPassword` its **User Name** and **Password**. One account can hold
several centrals with the same User Name and Password and different UIDs 📄.

On the panel side, the IP1 or XGPRS module keeps the central connected to the
cloud when *Abilita servizio Cloud* is 1, with a ping every 30 s over SSL 📄.
With *Telegestione* set to 2 (remote programming) the app is inactive 📄.

`layout: "list"` returns only a summary (`generalStates` with counters);
`layout: null` returns the whole central document under
`centrals.<centralID>` ✅. The reply carries `status` `ok`; the app ignores a
full reply with any other status 📱.

The app keeps its list of centrals (credentials and a local name) on the phone
and sends it with every request 📱: first `layout: "list"` for all of them, then
`layout: null` for each central whose summary has `statusID` 1, one central per
request 📱. The client asks for the full document of its central directly.

Each central carries:

| Field | Meaning |
|---|---|
| `amcProtoVer` | protocol version, see [Protocol versions](#protocol-versions) ✅ |
| `realName` | name given to the central ✅ |
| `statusID` | `1` working ✅ 📱 (only then the app asks for the full document); `0` wrong central credentials ⚠️; `-1` not available ⚠️ |
| `status` | text such as `working X412/3.73`; model and firmware come from here ✅. A text containing `syncing` makes the app show a spinner 📱 |
| `generalStates` | `armedCount`, `anomalyCount`, `redalertCount`: the icon of the central in the app's list ✅ 📱 |
| `data` | sections, see [The central document](#the-central-document) ✅ |
| `ipCameras`, `videos` | IP cameras and recorded videos, shown by the app on versions 2 to 4 📱; `videos` is present on the X412/3.73 too ✅ |
| `installerEnabled` | installer access, version 3 📱 |

Errors seen:

- `{"status": "error", "message": "not logged, please login"}`: the cloud forgot
  the token; log in again on the same connection ⚠️.
- `"wrong login …"` in a central's `status` can be **transient** on a central
  that worked a moment before ⚠️: the client retries a few times before asking
  the user to re-authenticate.
- Sometimes a reply arrives without its envelope, as just
  `{"<centralID>": {…}}`: the client treats it as a `getStates` reply ⚠️.

## Pushes

After a `getStates`, the cloud keeps the client up to date by itself. Two forms
exist, and the client handles both:

- **Full state** ✅: on the X412/3.73 the cloud sends a complete `getStates`
  reply (`layout: null`) on every change, within a second of the event; while a
  motion detector is active that is one message every 1–5 s. No `applyPatch`
  arrived in 20 minutes of recording.
- **Patches** 📱: the app handles `applyPatch` messages, described below; third
  parties report receiving them ⚠️. Not seen on the X412/3.73.

### `applyPatch`

The cloud pushes changes as [JSON Patch](https://www.rfc-editor.org/rfc/rfc6902)
operations on the document `{"centrals": {<centralID>: <central>}}` 📱:

```json
{"command": "applyPatch", "patch": [
  {"op": "replace", "path": "/centrals/<id>/data/2/list/19/states", "value": {…}}
]}
```

One AMC twist, copied from the app: the number after `/data/` is the `index`
field of a section and the number after `/list/` is the `index` field of an
entry, **not** a position in the array. `add` to `/list/0` inserts at the head
of the list (how new notifications arrive). The app applies the operations one
by one and skips one that fails 📱; the client applies them one by one too, and
reloads the whole state when one does not fit.

### Other pushes 📱

| Command | Content and what the app does |
|---|---|
| `checkCentrals` | asks for a refresh: the app sends `getStates` with `layout: "list"`, then the full document of each working central |
| `updateVideoList` | `videos`: the recorded videos of one central (`panelID` is its id); the app replaces that central's `videos` |
| `visitedOK` | answer to `setVisited`: the app marks the notifications of the central as read (`unvisited` 0 on section 5) |

The client answers `checkCentrals` with a full `getStates` and ignores the
other two.

## The central document

`data` is a list of sections, matched by their `index` field, not by position
✅ 📱. The app reads exactly these 📱:

| index | Section | Content |
|---|---|---|
| 0 | groups (GRUPPI) | partitions that can be armed |
| 1 | areas (AREE) | partitions that can be armed; the app hides them on version 3 |
| 2 | zones (INGRESSI) | detectors |
| 3 | outputs (USCITE) | |
| 4 | system status (STATO SISTEMA) | see below |
| 5 | notifications | event log, newest first |
| 7 | central users | versions 2 to 4, see [Central users](#central-users-versions-2-to-4) |

A section with `index` 6 holding `model` and `firmwareVersion` is reported ⚠️;
the app does not read it 📱.

Each section has its own `name` and `unvisited`. Entries of sections 0–4 have
`Id`, `index`, `name`, `group` (the section index), `states`, `filters`,
`sonIDs`, `notifications` and `unvisited`; notifications (section 5) have no
`Id` or `sonIDs` ✅.

### Membership

`sonIDs` of a group is a bit mask of its areas, `sonIDs` of an area a bit mask
of its zones (bit *n* = entry with index *n*) ✅ 📱. For example `5 = 0b101` is
areas 0 and 2. The app takes the zones of a group from its visible areas 📱.
`filters` (`"<section>.<index>"`) lists the entry itself ✅; replies recorded in
2022 also listed the groups and areas containing a zone there. Both encodings
give the same memberships. The app does not read `filters` 📱.

### Notifications (section 5)

Each notification has `category`, `centralGroup` and `centralIndex` (the
section and the entry that raised the event), `centralDate`, `serverDate` and
`visited` ✅. Categories: 2 alarm (with `redalert`) ✅, 3 fault ✅, 6 video event
📱: the entry that raised it holds a `videoID`, which the app opens.

### State flags

| Flag | Groups and areas | Zones | Status |
|---|---|---|---|
| `bit_showHide` | entry visible | entry visible | ✅; the app hides every entry without it 📱 |
| `bit_on` | **armed** | included (0 = bypassed) | ✅ partitions (`armedCount` equals the partitions with `bit_on`); zones ❓ bypass not yet tried |
| `bit_armed` | 0 | part of an armed partition | ✅ (set on every zone of the armed partitions, never on a zone outside them) |
| `bit_opened` | | open, or motion detected | ✅ (doors, windows and motion detectors, also while disarmed); not read by the app 📱 |
| `anomaly` | a zone of the partition is not at rest | always together with `bit_opened`; alone it would be a fault | ✅ partitions and zones · ❓ zone fault never seen alone |
| `redalert` | alarm | alarm | ❓ seen only on alarm notifications so far |
| `bit_notReady` | not ready to arm (a zone is not at rest) | | ✅; not read by the app 📱 |
| `progress` | ? | | ❓; for system status entries see below |
| `bit_exludable` | the entry can be operated | the entry can be operated | ✅ set on every group, area, visible zone and output of the X412/3.73, on no system entry; the app shows a switch only on entries with it 📱 |

The app shows a zone as at rest (green), open (orange) or in alarm (red) 📄,
which matches `bit_opened` and `redalert`.

A zone that becomes active flags `anomaly` and `bit_notReady` on every group
and area listed in its `filters` ✅ (recorded: opening a window made the groups
and areas containing it "not ready", closing it cleared them).

In the app, the icon of an entry follows `bit_on` first, then `bit_armed`,
`anomaly` and `redalert`, in increasing severity 📱. Outputs use `bit_on` for
"active" 📱.

`bit_exludable` is broader than its name: the switch it enables sends a
`setStates` on the entry's own section, so it arms a group or area, and
presumably includes or bypasses a zone and turns an output on or off 🔎. Only
arming is confirmed ✅.

### System status entries (section 4)

The AMC Plus app shows exactly these system states: battery charge, mains
power, tamper, GSM signal, PSTN line, peripherals and radio 📄 (manual v1.72).
Names are localised by the central, so the client matches them by index
(X412/3.73) ✅: 0 GSM signal, 1 battery, 2 mains power, 3 phone line, 4 panel
tamper, 5 line tamper, 6 peripherals, 7 connections, 8 wireless. GSM and battery
report a level in `progress` on a 0–15 scale ✅ (the battery reads 15); the app
shows it as a percentage rounded down, `progress × 100 / 15` 📱, and so does the
client. A fault is `anomaly` or `redalert` ❓.

## Commands on a central

Commands carry the session `token` and, unless noted, the central's
credentials (`centralID`, `centralUsername`, `centralPassword`).

### `setStates`

```json
{
  "command": "setStates",
  "token": "…",
  "centralID": "…", "centralUsername": "…", "centralPassword": "…",
  "group": 0, "index": 1, "state": true
}
```

`group` is the section of the entry (0 groups, 1 areas; the app also sends 2
and 3 for zones and outputs 📱), `index` the entry; `state` is the JSON boolean
`true` (arm, include, turn on) or `false` ✅. The cloud silently ignores `1` and
`null`: no reply, no change ✅. `group: -1, index: -1` addresses the whole
central 📱; the app offers it only when an area has `bit_exludable`, and never on
version 3. There is no reply to a valid command either: the new state arrives
as a push, within about 3 seconds on the X412/3.73 ✅.

Versions 2 to 4 add the central user who gives the command 📱:

```json
{…, "state": true, "userPIN": "1234", "userIdx": 3}
```

`userPIN` is a **string** (the user's code), `userIdx` a **number** (the index
of that user in section 7). Version 1 sends neither.

Arming a group whose `sonIDs` are 5 (areas 0 and 2) on the X412/3.73 ✅:

- `bit_on` became 1 on the group and on both areas, and `armedCount` went from
  0 to 3: it counts the groups and areas with `bit_on`;
- `bit_armed` became 1 on every zone of those areas, and on no other zone;
- no intermediate state was reported (no exit delay visible), and no
  notification was added;
- disarming cleared all of the above within 2 seconds.

### `setVisited`

Marks notifications as read; the cloud answers with `visitedOK` 📱.

- Version 1: one message per visible notification, with
  `"group": <centralGroup>, "index": <centralIndex>` of that notification 📱.
- Versions 2 to 4: a single message for the central, with no `group` or
  `index` 📱.

### Commands of some versions only 📱

| Command | Fields besides `command` and `token` | Versions | Reply |
|---|---|---|---|
| `requestPrePostVideo` | central credentials, `userIndex`, `userPIN`, `detectorIndex`; `"ipCamera": true` for an IP camera | 2, 3, 4 | none handled; the video presumably arrives with `updateVideoList` 🔎 |
| `panic` | `central` (the central id), `userPIN`, `userIdx`, `group`, `index` | 3 | none handled |
| `changeUserPIN` | `centralID`, `currentUserPIN`, `newUserPIN` | 3 | `changeUserPIN` with `status` `ok` |
| `installerEnabled` | central credentials, `installerEnabled` true or false | 3 | none handled |
| `setPanelPassword` | `centralID`, `centralCurrentPassword`, `centralPassword` (the new one) | all | `setPanelPassword` with `status` `ok` |

Notes:

- `panic` names the central with the key **`central`**, not `centralID`, and
  sends no central username or password 📱. `group` and `index` are those of
  the group chosen on the panic screen. Whether the cloud accepts it as written
  is unknown ❓.
- `requestPrePostVideo` names the user **`userIndex`**, not `userIdx` 📱.
- `setPanelPassword` changes the password of the central's *Account Cloud*,
  not a user code 🔎.
- `installerEnabled` is the switch the app labels "This option enable installer
  to access panel configuration on LARIO service" 📱.

## Protocol versions

The app reads the version as `amcProtoVer`, and takes a missing value (or `0`,
`null`, an empty string) as 1 📱. It has behaviour of its own for versions 2, 3
and 4 only; any other value is handled like version 1 🔎. The client takes a
missing value as 1, rejects other invalid values, and supports version 1 only:
setup stops with a clear message for any other version.

| Feature | v1 | v2 | v3 | v4 |
|---|:-:|:-:|:-:|:-:|
| Central users (section 7), PIN screen, `exclusionLists` | | ✔ | ✔ | ✔ |
| `userPIN` and `userIdx` in `setStates` | | ✔ | ✔ | ✔ |
| Whole-central switch (`group` and `index` -1) | ✔ | ✔ | | ✔ |
| Switch on each group | ✔ | ✔ | | ✔ |
| Areas tab (section 1) | ✔ | ✔ | | ✔ |
| Arming through the group's areas | | | ✔ | |
| `setVisited` | per notification | per central | per central | per central |
| Recorded videos, IP cameras, `requestPrePostVideo` | | ✔ | ✔ | ✔ |
| `panic`, `changeUserPIN`, `installerEnabled` | | | ✔ | |

All marks in this table are 📱. Which models and firmware report which version
is not documented ❓; see [Firmware generations](#firmware-generations).

### Version 1 (implemented)

Used by the X412 with firmware 3.73 ✅, and the only version the integration
supports. No user code: a command needs only the session and the central's
credentials ✅. Everything above marked ✅ was observed on this central.

### Versions 2 and 4 (not implemented)

Same sections and flags as version 1, as far as the app shows 📱; the app makes
no difference between the two. What changes:

- the app shows the central only after a user has entered a valid code on the
  PIN screen, and then filters the document for that user (see below) 📱;
- `setStates` carries `userPIN` and `userIdx`;
- `setVisited` is one message per central;
- recorded videos and IP cameras.

The existing model fits: an adapter needs `requires_user_pin=True` and must send
the code as a string and the user index as a number. The index can be looked up
in section 7 from the code, as the app does.

### Version 3 (not implemented)

Everything in version 2, plus `panic`, `changeUserPIN` and `installerEnabled`,
but 📱:

- no whole-central switch and no switch on group rows; the areas tab is hidden;
- a group is armed from its detail screen, which lists its areas (`sonIDs`) and
  has three actions: `setStates` `true` on the group's first area, the same on
  its second area, and `setStates` `false` on every area of the group with
  `bit_on` 1. Each is a separate command on section 1 with the user's code.

🔎 The first two actions are likely the usual "total" and "partial" arming
modes. For this integration, version 3 means arming areas rather than groups,
and having no whole-central command.

### Central users (versions 2 to 4)

```json
{"index": 7, "users": {
  "<user code>": {"name": "…", "index": 3, "exclusionLists": {…}}
}}
```

The PIN screen looks the typed code up **as a key** of `users` 📱: the code is
checked on the phone, not by the cloud, and then sent as `userPIN` with every
command. The app remembers the user on that phone, optionally behind the
phone's biometrics 📱. 🔎 For the lookup to work, the keys must be the codes as
typed: **the document the cloud sends would carry the codes of every user of
the central**. A capture from a version 2+ central is needed to confirm it ❓.
`tools/anonymize.py` replaces these keys like any other user code.

`exclusionLists` says what the user may not see 📱:

```json
{"<section index>": [<flag>, [<entry index>, …]], …}
```

- the listed entries are removed from that section;
- for section 5, a `false` flag removes the notifications altogether;
- the app then recomputes `generalStates` on what is left: `armedCount` from
  the areas with `bit_on`, `redalertCount` from the areas with `redalert`,
  `anomalyCount` from the areas and system entries with `anomaly`.

### Firmware generations

AMC documents these firmware generations 📄: X series 3.72 and 3.73, X V series
4.0 to 4.40, K series 1.77, K V series 2.0 to 2.40 (compatibility matrices,
2020–2025). Which protocol version each generation uses is not documented; only
the X412 with 3.73 is confirmed as version 1 ✅.

Replies may omit `realName` ⚠️: the client then names the central after its
model.

See [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-protocol-version).

## Open questions

- Do the keys of `users` hold the user codes in clear? Needs a version 2+
  capture.
- Does the cloud check `userPIN`, or pass it on to the central?
- Does the cloud accept `panic` with `central` instead of `centralID`, and does
  it answer?
- Do zone bypass and output commands (`setStates` on sections 2 and 3) work as
  the app's switches suggest?
- Which models and firmware report `amcProtoVer` 2, 3 and 4?
