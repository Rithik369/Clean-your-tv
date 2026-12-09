# Security policy

## Reporting a problem

Please report security problems privately with GitHub's **Report a vulnerability** button on the
[Security tab](https://github.com/Rithik369/Clean-your-tv/security). If that button isn't shown,
open an issue that only asks for a private contact, without details.

Please include the command you ran, the TV model, and what happened. You can expect a reply within
a week. Fixes are released on `main` and credited to the reporter unless you prefer otherwise.

Only the latest version on `main` is supported.

## What Clean-your-tv promises

These rules are enforced in code and covered by tests. Breaking one is a security bug.

| Rule | Where it is enforced |
|---|---|
| Talks only to home-network IP addresses; host names are refused | `cleantv/netutil.py` |
| Opens no listening ports, relays or servers | whole project (SSDP discovery only collects replies for a few seconds) |
| Verifies TLS certificates and host names; refuses redirects for downloads | `cleantv/dnslists.py` |
| Downloads only from an allowlist (`raw.githubusercontent.com`), over HTTPS, at most 8 MB | `cleantv/dnslists.py` |
| Refuses device descriptions with DOCTYPE or ENTITY declarations (checked by the XML parser, in any encoding), caps them at 64 KB, reads them only from the device that answered | `cleantv/discover.py` |
| Runs `adb` with an argument list, never through a shell; every value sent to the TV shell must fully match `[A-Za-z0-9_.:/=@%+,-]+` | `cleantv/android/adb.py` |
| Never disables system, security, Google Play, home screen, keyboard, TV input or updater packages without an explicit, typed override | `cleantv/android/packages.py`, `workflow.py` |
| Records each change in the backup before making it, so an interrupted run can be restored | `cleantv/android/backup.py`, `workflow.py` |
| Rolls back automatically when the home screen no longer starts or Settings or the keyboard disappears; keeps debugging on if a rollback can't finish | `cleantv/android/workflow.py`, `cli.py` |
| Switches debugging off at the end and reports success only after the port is closed or the USB connection is gone | `cleantv/android/workflow.py` |
| Needs no administrator rights and installs nothing on the computer | whole project |
| Uses no third-party Python packages | `pyproject.toml` (`dependencies = []`) |
| Sends no telemetry | whole project |

## Your own setup

- Turn debugging off on the TV when you finish, and revoke USB debugging authorizations in
  Developer options.
- Keep the TV's software updates on, and put the TV on a guest or IoT network.
- Treat plan and backup files as personal: they contain your TV's model and serial number.
