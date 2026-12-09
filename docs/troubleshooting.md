# Troubleshooting

## The integration does not set up

| Message | What to do |
|---|---|
| The AMC cloud rejected the email or the password | Check them by signing in to the AMC Plus app. |
| The central rejected the username or the password | Use the central user and password you entered in the app, not the installer code. |
| The central is not connected to the AMC cloud | The central is offline or has no internet connection. Home Assistant retries by itself. |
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

1. Download the diagnostics from the integration page (they contain no
   credentials, ids or names).
2. Note what the AMC Plus app shows at the same moment.
3. Open an issue with both.

## Debug logs

```yaml
logger:
  logs:
    custom_components.amc_cloud: debug
```

Debug logs show every message exchanged with the cloud, with credentials, tokens
and central ids hidden. Zone names are not hidden: check before sharing.
