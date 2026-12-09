# Security policy

This integration handles the credentials of your AMC cloud account and of your
alarm central, and can arm and disarm it.

## Reporting a vulnerability

Please do not open a public issue. Use GitHub's
[private vulnerability reporting](https://github.com/fuzziness/ha-amc-cloud/security/advisories/new)
instead. You will get an answer within a week.

## What the integration does with your data

- Credentials are stored in the Home Assistant config entry, like every other
  integration, and sent only to `service.amc-cloud.com` over TLS.
- Logs and diagnostics hide credentials, tokens, PINs and central ids.
- Nothing is sent anywhere else.

Weaknesses of the AMC cloud itself (for example, the central password travelling
in every command) are outside the control of this project; report them to AMC
Elettronica.
