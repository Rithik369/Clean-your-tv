# Security review: Gathin23/cleanyourtv

| | |
|---|---|
| Reviewed | [Gathin23/cleanyourtv](https://github.com/Gathin23/cleanyourtv) at commit `e48b613` (2026-12-08) |
| Date | 2026-12-09 |
| Why | The owner of this repository asked whether that project could harm their TV, laptop or Wi-Fi before using it |
| Method | Read-only. A shallow clone was inspected; none of its code, scripts or builds were run |

## Verdict

**No malicious code was found.** Nothing in that project attacks the computer, the TV or the Wi-Fi
network. The findings below are design weaknesses and risky optional setups, not hidden behaviour.

That project can't help this repository owner's TV anyway: it needs `adb`, and a 2014 Samsung TV
(UA32H4500) has none.

## What was checked

| Check | Result |
|---|---|
| Download-and-run, obfuscated code (`eval`/`exec`, encoded PowerShell, base64 or hex blobs) | None found |
| Access to Wi-Fi passwords, browser data, SSH keys, tokens, clipboard or files outside the repo | None found. The only file read from the home folder is `~/.android/adbkey`, used locally for adb |
| Persistence: scheduled tasks, services, startup entries, registry, PATH or profile edits | None found |
| Changes to firewall, Defender, hosts file, DNS or proxy; requests for administrator rights | None found |
| Network scanning | None found. Every connection goes to the single TV address the user gives |
| Outbound connections in executable code | The TV on the LAN; Gradle, Google Maven, Maven Central and the Gradle Plugin Portal for builds; PyPI; Docker Hub (image pinned by digest) and `dl.google.com` (SHA-256 checked) for the optional Docker build; optional extras: `api.jolpi.ca` (race calendar theme), `upload.wikimedia.org` (theme photos, SHA-256 checked) and the Perfetto trace engine |
| Gradle wrapper | All 34 `gradle-wrapper.jar` files are identical, SHA-256 `498495120a03b9a6ab5d155f5de3c8f0d986a449153702fb80fc80e134484f17`, which matches the official checksum published for Gradle 8.9. The distribution SHA-256 pins for Gradle 8.9 and 8.11.1 match the official values |
| Python dependencies | `adb-shell`, `rsa`, `cryptography`, `pillow`, `pillow-heif` and `perfetto` are the genuine PyPI projects; no look-alike names |
| Hidden Unicode (bidirectional overrides, tag characters, invisible characters) in 3,707 text files | None in code. Only an intentional BOM and zero-width space inside two unit tests, and joiner marks inside non-Latin text in the docs |
| Instructions aimed at AI coding assistants (`PROMPT.md`, `AGENTS.md`, docs, examples) | No prompt injection: nothing tells an assistant to run unrelated commands, send data, push, open pull requests or hide anything |
| Android launcher and 41 add-ons | No remote code loading, no listening servers, no data collection. The launcher has no internet permission. Add-ons that use the network are installed separately and talk to services the user configures |

## Findings and how Clean-your-tv avoids them

Severity is for a home user following that project's documentation.

| # | Severity | Where (in the reviewed project) | Finding | How Clean-your-tv handles it |
|---|---|---|---|---|
| [1](https://github.com/Rithik369/Clean-your-tv/issues/1) | Medium | `examples/*/debloat.txt` (46 of 570 lists), applied by `tools/disable.sh` | Some example lists disable firmware and security updaters. Only the assistant prompt says to ask first (`AGENTS.md:47`); the script applies whatever the list says | Updaters are protected in code ([`packages.py`](cleantv/android/packages.py)). They can only be added by name, need `--allow-updaters` plus a typed confirmation, and `apply` re-checks every package even in an edited plan |
| [2](https://github.com/Rithik369/Clean-your-tv/issues/2) | Medium | `docs/firmware-updates.md:53`, `examples/sber-salute-tv-at30a6/README.md:45`, `examples/ffalcon-r34a0-cn/debloat.txt:20` | Optional setups keep network adb (port 5555, unencrypted) or app installs switched on across restarts | `apply` and `restore` switch debugging off by default and report success only once the TV stops accepting debugging connections. `scan` warns when adb is set to persist or accepts connections without approval. Clean-your-tv never runs `adb tcpip` or sets `persist.*` properties |
| [3](https://github.com/Rithik369/Clean-your-tv/issues/3) | Low | Add-ons `ad-blocking`, `releases`, `smart-home`, `tv-hub` | Plain-HTTP addresses are accepted, so tokens and passwords can cross the Wi-Fi unencrypted | Clean-your-tv handles no credentials. Its only internet connection, the optional blocklist download, is HTTPS-only |
| [4](https://github.com/Rithik369/Clean-your-tv/issues/4) | Low | `docs/REMOTE.md:51` | The remote-help guide's Tailscale subnet router opens the whole home network to that tailnet | No remote-access features |
| [5](https://github.com/Rithik369/Clean-your-tv/issues/5) | Low | `PROMPT.md:128` | The optional ad-blocking setting sends every DNS lookup from the TV to AdGuard | Blocklists are generated for the user's own blocker; no third-party resolver is configured |
| [6](https://github.com/Rithik369/Clean-your-tv/issues/6) | Low | `tools/relay.py:23`, `tools/relay.py:192` | While running, the relay forwards `127.0.0.1:15555` to the TV's adb with no authentication | No relays or servers. The only socket that receives anything is discovery's, open for a few seconds to collect replies |
| [7](https://github.com/Rithik369/Clean-your-tv/issues/7) | Low | `tools/tv.py:228`, `tools/tv.py:233` | The adb private key in a file gives full control of the TV to anyone who copies it (normal for adb) | Uses the official adb tool and its key store, and tells the user to revoke debugging authorizations when finished |
| [8](https://github.com/Rithik369/Clean-your-tv/issues/8) | Low | `tools/philips-api.py:92` | TLS certificate and host-name checks are turned off (read-only calls) | Certificates and host names are always verified; a test asserts it |
| [9](https://github.com/Rithik369/Clean-your-tv/issues/9) | Low | `tools/manage.py:1016` | Starts PowerShell with `-ExecutionPolicy Bypass` for its own script (that process only) | Pure Python; no PowerShell or shell scripts |
| [10](https://github.com/Rithik369/Clean-your-tv/issues/10) | Low | `addons/frigate-glance/.../FrigateApi.java:180`, `:214` | TLS trusts the first certificate it sees and skips host-name checks | No trust-on-first-use; standard verification only |
| [11](https://github.com/Rithik369/Clean-your-tv/issues/11) | Low | `addons/tv-hub/tools/make_fixtures.py:5` | A developer tip runs `python3 -m http.server`, which listens on every network interface | No servers of any kind |
| [12](https://github.com/Rithik369/Clean-your-tv/issues/12) | Low | `launcher/app/src/main/AndroidManifest.xml:15` | The launcher holds precise location, used only to show the Wi-Fi name (it has no internet permission) | Installs no apps on the TV and grants no permissions |

Each finding number links to its issue in this repository (#1 to #12).

## Limits of this review

This was a point-in-time, read-only review of one commit. It is not a guarantee, and later changes
to that project are not covered. Clean-your-tv is an independent implementation: no code from the
reviewed project is used here.
