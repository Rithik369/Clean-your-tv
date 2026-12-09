# Clean-your-tv

[![CI](https://github.com/Rithik369/Clean-your-tv/actions/workflows/ci.yml/badge.svg)](https://github.com/Rithik369/Clean-your-tv/actions/workflows/ci.yml)
![License: MIT](https://img.shields.io/badge/license-MIT-blue)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)

Privacy clean-up and safe debloating for smart TVs, run from your own computer.

- **Any TV:** finds your TV's year and software from the model number and gives you remote-control
  steps that switch off content recognition (ACR), ad tracking and pop-up apps. Each step says how
  to undo it.
- **Your network:** finds TVs on your Wi-Fi, shows which remote-control and debugging services a TV
  exposes, and builds DNS blocklists that never block updates.
- **Android TV, Google TV and Fire TV:** switches off preinstalled ad, tracking and recommendation
  apps over `adb`. It plans first, backs up, checks the TV still works and closes debugging at the
  end.

It is plain Python with **no third-party packages**. It never connects outside your home network
unless you ask it to download a blocklist, and it changes nothing on a TV unless you apply a plan
you have read.

> Clean-your-tv is an independent, original project. It is not affiliated with Samsung, LG, Sony,
> Google, Amazon, Roku, Vizio or the CleanYourTV project. It was designed after a security review
> of that project (see [SECURITY-REVIEW.md](SECURITY-REVIEW.md)), and none of its code is used here.

## Quick start

You need Python 3.9 or newer. Nothing else for TVs that aren't Android.

```text
git clone https://github.com/Rithik369/Clean-your-tv
cd Clean-your-tv
python -m cleantv identify UA32H4500FUXXL
python -m cleantv guide UA32H4500FUXXL
```

To get a `cleantv` command, install it with `python -m pip install .`. All examples below use
`cleantv`; `python -m cleantv` works the same without installing.

### Example: Samsung UA32H4500FUXXL (32 in / 80 cm, 2014)

```text
$ cleantv identify UA32H4500FUXXL
Model:      UA32H4500FUXXL
Brand:      Samsung
Year:       2014
Size:       32 in (81 cm)
Panel:      LED-backlit LCD
Series:     Series 4 (H4500)
Sold in:    India
Platform:   Samsung Smart TV, pre-Tizen platform (Orsay)
Guide:      samsung-orsay
Confidence: high
```

Samsung Smart TVs from 2011 to 2014 have no developer bridge, so no tool can uninstall their apps.
What you can do, all with the remote, is in the generated guide:
[docs/guides/samsung-ua32h4500.md](docs/guides/samsung-ua32h4500.md). In short:

1. `MENU > Support > Software Update`: install the last update Samsung released.
2. `MENU > Smart Features > Terms & Policy`: untick the optional notices such as **SyncPlus and
   Marketing** (Samsung's older name for viewing-data collection) and interest-based advertising.
3. `MENU > Smart Features > Apps Settings`: Auto Ticker and push notifications off.
4. Delete apps you never use. Optionally run `MENU > Smart Features > Smart Hub Reset`.
5. Put the TV on a guest Wi-Fi network, or keep it offline and stream with an updated stick:
   TVs from this generation no longer get security fixes.
6. Block Samsung trackers at the router: `cleantv dns --brand samsung --out tv-blocklist.txt`.

## Commands

| Command | What it does | Touches the TV? |
|---|---|---|
| `cleantv identify MODEL` | Brand, year, size, market and software platform from the model number | No |
| `cleantv guide MODEL` | Remote-control privacy steps for that TV (`--platform` to choose, `--list`, `--format markdown`) | No |
| `cleantv discover` | Finds TVs on your network with SSDP, the discovery phones use to cast | Reads the TV's public device description |
| `cleantv exposure TV-IP` | Shows which remote-control and debugging ports answer, with advice | Opens and closes a connection, sends nothing |
| `cleantv dns` | Builds a tracker blocklist (hosts, domains, adblock or dnsmasq format) | No |
| `cleantv android ...` | Safe debloat for Android TV, Google TV and Fire TV (below) | Only `apply`, `restore` and `close` |

Guides cover Samsung 2011-2014, Samsung Tizen 2015-2018, 2019-2021 and 2022 onwards, LG webOS,
Roku, Vizio, Android TV, Google TV and Fire TV, plus a general checklist. Steps whose menu names
move between models are marked *menu names vary*, and the sources are listed under each guide.

## Android TV, Google TV and Fire TV

You need Google's [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools)
for `adb`. On the TV, unlock Developer options (press the build number seven times) and turn on
USB or network debugging.

```text
cleantv android pair 192.168.1.20:37123  # Android 11+: wireless debugging pairing code
cleantv android connect 192.168.1.20     # accept the prompt on the TV
cleantv android scan                     # read-only report
cleantv android plan --out plan.json     # profiles: safe (default), balanced, none
cleantv android apply plan.json          # asks you to type APPLY
cleantv android restore ~/.cleantv/backups/<file>.json
cleantv android close                    # switch debugging off and check the port
```

How it keeps the TV safe:

- **Plans before changes.** `scan` and `plan` only read. A plan is a JSON file you can read and
  edit; `apply` rejects it if it belongs to another TV or older software.
- **Nothing is uninstalled.** Packages are disabled with `pm disable-user`, which can always be
  undone.
- **Protected packages.** System, Google Play and security, the current home screen, keyboards,
  TV inputs and **all software updaters** are refused. Updaters can only be added by name, with
  `--allow-updaters` and a second typed confirmation.
- **Backup first, health check after.** Each change is written to a backup under
  `~/.cleantv/backups` before it is made, so even an interrupted run can be restored. Afterwards
  the TV briefly opens its home screen to confirm it still starts, and checks Settings and the
  keyboard. If anything fails, every change is rolled back automatically; if the rollback can't
  finish, debugging stays on so you can run `restore`.
- **Debugging is closed at the end.** `apply` and `restore` switch debugging off and confirm that
  the TV no longer accepts debugging connections, unless you pass `--keep-adb-open`. For a clean
  finish, also choose *Revoke USB debugging authorizations* in Developer options so the computer's
  key is forgotten.
- **No command injection.** adb runs with an argument list, and every value sent to the TV's shell
  must match a strict character set.

## DNS blocklists

```text
cleantv dns --brand samsung --out tv-blocklist.txt
cleantv dns --brand lg,roku --format adblock --out tv-blocklist.txt
cleantv dns --brand samsung --fetch hagezi-samsung --format adblock --out tv-blocklist.txt
cleantv dns --list-keep
```

The built-in list is small and every entry has a source. `--fetch` downloads a larger maintained
list from HaGeZi or Perflyst over HTTPS, with the certificate checked, redirects refused and an
8 MB limit. Every entry from every source is checked against a **never-block list** of update,
clock, app-store and sign-in servers, and anything that would block one of them is left out. For
example, a list that blocks all of `samsungcloudsolution.com` would also cut off the 2014 update
check, so that entry is dropped. Downloaded lists keep their own licenses; they are written into
your file, not into this repository.

## Security

- Talks only to home-network addresses (10.x, 172.16-31.x, 192.168.x, link-local). Host names
  are refused, so a typo can't send it elsewhere.
- Opens no listening ports and runs no relay. Discovery only listens for the few seconds it takes
  replies to arrive.
- TLS certificates are always verified. Nothing needs administrator rights, and nothing is
  installed on the computer.
- No telemetry.

See [SECURITY.md](SECURITY.md) to report a problem, and [SECURITY-REVIEW.md](SECURITY-REVIEW.md)
for the review that shaped these rules.

## Development

```text
python -m unittest discover -s tests -t . -v
```

The tests use a fake TV, so they need no device and no network. See
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. Copyright (c) 2026 Rithik. See [LICENSE](LICENSE).

Product names are trademarks of their owners and are used only to describe compatibility.
Changing TV settings is at your own risk; every step in this project can be undone, except a
reset, which says so.
