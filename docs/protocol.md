# The AMC cloud protocol

What this integration knows about the protocol between the **AMC Plus** app and
the AMC cloud, and how much of it is confirmed. AMC documents the panels and the
app, not the protocol: everything here comes from

- AMC technical documentation: installation manual *K-X series IT v1.72*, the
  *Compatibilità accessori centrali Serie X* tables (2020), price lists and
  catalogues (2019–2021);

- the code of the AMC Plus Android app (versions 2.2.4 and 3.0.4), read to
  understand which messages it sends;
- traffic recorded with `tools/amc_probe.py` on an X412 central, firmware 3.73;
- reports of another integration for the same cloud,
  [vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm), used only as
  hints: nothing from there counts as confirmed.

Markers: ✅ confirmed on a real central · 📄 stated in AMC documentation ·
📱 read in the code of the AMC Plus app (3.0.4) · ⚠️ reported by third parties, not verified (the client handles it
defensively) · ❓ hypothesis.

## Transport

| | |
|---|---|
| Endpoint | `wss://service.amc-cloud.com/ws/client` (the app also knows `service-test.amc-cloud.com`) ✅ |
| Framing | one JSON object per text frame; requests and replies share the `command` field, there is no request id ✅ |
| Keep-alive | the app sends a WebSocket **ping frame** every 50 s 📱; idle sessions are dropped after about a minute ✅ |
| Session | a login token is valid only on the connection that obtained it: log in again after every reconnection ⚠️ |

## Cloud level (same for every protocol version)

### `loginUser`

```json
{"command": "loginUser", "data": {"email": "…", "password": "…"}}
```

The password is sent as typed, with no hashing (app 3.0.4) ✅. Reply: `status`
is `Logged` on success, with the session token in `user.token` ✅. Other
statuses: `Wrong password` ✅ (the email exists); `User not found` ⚠️ and
`too many requests` ⚠️ (rate limiting: the client waits 10 minutes before trying
again).

### `getStates`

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
`centrals.<centralID>` ✅.

Each central carries:

| Field | Meaning |
|---|---|
| `amcProtoVer` | protocol version; missing means 1 (as in the app) ✅ |
| `realName` | name given to the central ✅ |
| `statusID` | `1` working ✅ 📱; `0` wrong central credentials ⚠️; `-1` not available ⚠️ |
| `status` | text such as `working X412/3.73`; model and firmware come from here ✅ |
| `data` | sections, see the protocol version below ✅ |

Errors seen:

- `{"status": "error", "message": "not logged, please login"}`: the cloud forgot
  the token; log in again on the same connection ⚠️.
- `"wrong login …"` in a central's `status` can be **transient** on a central
  that worked a moment before ⚠️: the client retries a few times before asking
  the user to re-authenticate.
- Sometimes a reply arrives without its envelope, as just
  `{"<centralID>": {…}}`: the client treats it as a `getStates` reply ⚠️.

### Pushes

After a `getStates`, the cloud keeps the client up to date by itself. Two forms
exist, and the client handles both:

- **Full state** ✅: on the X412/3.73 the cloud sends a complete `getStates`
  reply (`layout: null`) on every change, within a second of the event; while a
  motion detector is active that is one message every 1–5 s. No `applyPatch`
  arrived in 20 minutes of recording.
- **Patches** 📱: the app handles `applyPatch` messages, described below; third
  parties report receiving them ⚠️. Not seen on the X412/3.73.

### `applyPatch` (push)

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
of the list (how new notifications arrive). The client applies operations one
by one, like the app; if one does not fit, it reloads the whole state.

### `checkCentrals` (push)

Sent by the cloud to ask the app to refresh: the client answers with a full
`getStates` 📱.

### Other messages

`updateVideoList`, `visitedOK`, `registerDeviceToken` / `unregisterDeviceToken`
(push notifications on the phone), `setUser`, `deleteUser`: not used by the
integration.

## Protocol version 1

Used by the X412 with firmware 3.73 ✅. The central document has these `data`
sections, matched by their `index` field:

| index | Section | Content |
|---|---|---|
| 0 | groups (GRUPPI) | partitions that can be armed |
| 1 | areas (AREE) | partitions that can be armed |
| 2 | zones (INGRESSI) | detectors; `filters` lists the groups and areas they belong to |
| 3 | outputs (USCITE) | |
| 4 | system status (STATO SISTEMA) | see below |
| 5 | notifications | event log, newest first; `category` 2 alarm (with `redalert`), 3 fault ✅ |

Every entry has `index`, `name`, `states`, `filters` and `sonIDs`.

Membership ✅: `sonIDs` of a group is a bit mask of its areas, `sonIDs` of an
area a bit mask of its zones (bit *n* = entry with index *n*). For example
`5 = 0b101` is areas 0 and 2. `filters` (`"<section>.<index>"`) lists the entry
itself; replies recorded in 2022 also listed the groups and areas containing a
zone there. Both encodings give the same memberships.

### State flags

| Flag | Groups and areas | Zones | Status |
|---|---|---|---|
| `bit_showHide` | entry visible | entry visible | ✅ |
| `bit_on` | **armed** | included (0 = bypassed) | ✅ partitions (`armedCount` equals the partitions with `bit_on`); zones ❓ bypass not yet tried |
| `bit_armed` | 0 | part of an armed partition | ✅ (set on every zone of the armed partitions, never on a zone outside them) |
| `bit_opened` | | open, or motion detected | ✅ (doors, windows and motion detectors, also while disarmed) |
| `anomaly` | a zone of the partition is not at rest | always together with `bit_opened`; alone it would be a fault | ✅ partitions and zones · ❓ zone fault never seen alone |
| `redalert` | alarm | alarm | ❓ seen only on alarm notifications so far |
| `bit_notReady` | not ready to arm (a zone is not at rest) | | ✅ |
| `progress` | ? (exit delay?) | | ❓ |
| `bit_exludable` | | can be bypassed | ❓ |

The app shows a zone as at rest (green), open (orange) or in alarm (red) 📄,
which matches `bit_opened` and `redalert`.

A zone that becomes active flags `anomaly` and `bit_notReady` on every group
and area listed in its `filters` ✅ (recorded: opening a window made the groups
and areas containing it "not ready", closing it cleared them).

In the app, the icon of an entry follows `bit_on` first, then `bit_armed`,
`anomaly` and `redalert`, in increasing severity 📱.

### System status entries (section 4)

The AMC Plus app shows exactly these system states: battery charge, mains
power, tamper, GSM signal, PSTN line, peripherals and radio 📄 (manual v1.72).
Names are localised by the central, so the client matches them by index
(X412/3.73) ✅: 0 GSM signal, 1 battery, 2 mains power, 3 phone line, 4 panel
tamper, 5 line tamper, 6 peripherals, 7 connections, 8 wireless. GSM and battery
report a level in `progress` on a 0–15 scale ⚠️ (the battery reads 15); a fault is `anomaly` or
`redalert` ❓.

### `setStates`

```json
{
  "command": "setStates",
  "token": "…",
  "centralID": "…", "centralUsername": "…", "centralPassword": "…",
  "group": 0, "index": 1, "state": true
}
```

`group` is the section (0 groups, 1 areas), `index` the entry; `state` is the
JSON boolean `true` to arm and `false` to disarm ✅. The cloud silently ignores
`1` and `null`: no reply, no change ✅. `group: -1, index: -1` addresses the
whole central 📱. There is no reply to a valid command either: the new state
arrives as a push, within about 3 seconds on the X412/3.73 ✅.

Arming a group whose `sonIDs` are 5 (areas 0 and 2) on the X412/3.73 ✅:

- `bit_on` became 1 on the group and on both areas, and `armedCount` went from
  0 to 3: it counts the groups and areas with `bit_on`;
- `bit_armed` became 1 on every zone of those areas, and on no other zone;
- no intermediate state was reported (no exit delay visible), and no
  notification was added;
- disarming cleared all of the above within 2 seconds.

## Protocol versions 2 and 3 (not implemented)

What is known so far, for whoever adds them:

- `setStates` also carries `userPIN` (the code of a central user) and `userIdx`
  (that user's number) 📱.
- The app reads the central users and their `exclusionLists` from the section
  with `index: 7` 📱. A section `index: 6` with `model` and `firmwareVersion` is
  reported ⚠️.
- AMC documents firmware generations 📄: X series 3.72 and 3.73, X V series
  4.0 to 4.40, K series 1.77, K V series 2.0 to 2.40 (compatibility matrices,
  2020–2025). Which protocol version each generation uses is not documented;
  only the X412 with 3.73 is confirmed as version 1 ✅.
- Replies may omit `realName` ⚠️: the client then names the central after its
  model.

See [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-protocol-version).
