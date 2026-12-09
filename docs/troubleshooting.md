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

The binary sensor **Cloud connection** tells whether the central is reachable
through the cloud. When it is off, every other entity is unavailable. The
integration reconnects by itself, waiting longer after each failed attempt (up
to 5 minutes). A single warning is logged when the connection is lost and an
info message when it comes back.

If the cloud rejects the credentials after they worked, the integration first
retries a few times (the cloud sometimes reports a wrong central login for a
while) and then asks you to sign in again.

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
