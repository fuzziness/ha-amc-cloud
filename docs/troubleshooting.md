# Troubleshooting

## The integration does not set up

| Message | What to do |
|---|---|
| The AMC cloud rejected the email or the password | Check them by signing in to the AMC Plus app. |
| The central rejected the User Name or the Password of its cloud account | Use the *Account Cloud* of the central, as entered in the app: on the keypad, *Utente → Parametri di rete → Account Cloud*. Not the installer or user codes. |
| The central is not connected to the AMC cloud | The central is offline, has no internet connection, or its IP/GPRS module is missing or off. Check that *Abilita servizio Cloud* is 1 (the central then pings the cloud every 30 s, per the AMC manual) and that *Telegestione* is not 2: in that mode the manual says the app is inactive. Home Assistant retries by itself. |
| The AMC cloud refused too many logins | The cloud rate limits logins. Wait 10 minutes; the integration waits on its own too. |
| Protocol version N is not supported yet | Your central uses a newer protocol. See [CONTRIBUTING.md](../CONTRIBUTING.md#adding-a-protocol-version), or open a [compatibility report](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml). |

## Entities are unavailable

The **Cloud connection** sensor switches off as soon as the session drops.
Other entities keep their last known values during the **Disconnection grace
period** (12 seconds by default). Check **Cloud connection** in automations
that need live data. Commands are blocked until a full state arrives.

The first reconnect attempt is immediate. Later attempts use exponential
backoff with jitter and do not extend the grace period. A short interruption
leaves a `Connection closed:` debug message. If the grace period expires,
the integration marks the other entities unavailable and logs one warning.
It logs recovery when a full state arrives, even if the values are unchanged.

An explicit offline report or invalid data makes entities unavailable
immediately (`no confirmed central state`). Login errors and rate limits
also bypass the grace period.

If the cloud rejects previously working central credentials, the integration
retries a few times before asking you to sign in again. Rejected account
credentials trigger reauthentication immediately.

## A state looks wrong

The meaning of some flags of the central is still being confirmed (see
[protocol.md](protocol.md)). If a zone or a group shows the wrong state:

Report the model, firmware, protocol version and the difference between Home
Assistant and AMC Plus. Do not attach full diagnostics, captures or logs to a
public issue. Older diagnostics can contain household activity.

## Debug logs

```yaml
logger:
  logs:
    custom_components.amc_cloud: debug
```

Transport debug logs show the names of commands sent and received, not their payloads.
