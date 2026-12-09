# Contributing

Thanks for helping. Corrections to menu paths are the most useful contribution: TV makers move
settings around between models and years.

## Ground rules

- **Original work only.** Don't paste code or text from other projects. Facts such as menu
  names and domain names are fine; cite where they come from.
- **Standard library only.** No third-party packages, so there is nothing to vet or update.
- **Safe by default.** Anything that changes a TV must be undoable, must go through a plan and a
  backup, and must keep the protections in [SECURITY.md](SECURITY.md).
- **No listening sockets, relays or telemetry.** Only talk to home-network addresses, except for
  HTTPS downloads the user explicitly asks for.
- **Plain ASCII output,** so it prints on every console.
- New source files start with:

  ```python
  # Copyright (c) 2026 Rithik
  # SPDX-License-Identifier: MIT
  ```

## Guides and blocklists

- A menu path that you checked on your own TV: say which model and software version.
- A path that differs between models: keep the step and set `varies=True`.
- A blocklist entry needs a source. A never-block entry needs the reason, such as "software
  updates" or "clock".

## Tests

```text
python -m unittest discover -s tests -t . -v
```

The tests use a fake TV (`tests/fake_tv.py`), so they need no device and no network. Add a test
for every behaviour you add or fix.
