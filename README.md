# ted5000-config

Set the flat utility rate, tax, fixed monthly charge and meter-read day on a
[TED 5000](https://www.theenergydetective.com/) energy gateway from the command
line, instead of clicking through its Footprints web UI. Standard-library
Python 3.8+, no dependencies.

## Why this exists

The TED 5000's built-in settings pages were written for browsers of its era.
In a modern browser you can view the gateway's pages, but changes to the utility
rate settings can't be saved. This tool talks to the gateway's settings API
directly, the same way the web UI does, so you can still make those changes.

## Install

Needs only Python 3.8+. Either download the single file:

```sh
curl -O https://raw.githubusercontent.com/dscheive/ted5000-config/main/ted5000_config.py
python3 ted5000_config.py show --host 192.168.x.x
```

or install the command with pipx:

```sh
pipx install git+https://github.com/dscheive/ted5000-config
ted5000-config show --host 192.168.x.x
```

## Usage

Run `set` with no options for interactive prompts and a confirmation step.
Or give everything on the command line:

```sh
# see what the gateway currently has
ted5000_config.py show --host 192.168.x.x

# preview the requests without sending anything
ted5000_config.py set --host 192.168.x.x --rate 0.15 --tax 5.5 --fixed 12.50 --meter-read-day 3 --dry-run

# apply, then read back and verify
ted5000_config.py set --host 192.168.x.x --rate 0.15 --tax 5.5 --fixed 12.50 --meter-read-day 3
```

`--tax` and `--fixed` default to 0. `--meter-read-day` is left unchanged if omitted.
Exit status: 0 ok, 1 gateway values didn't match after writing, 2 connection/parse error.

## What it does (and its limits)

Configures a single flat rate (one season, one tier, no time-of-use) via
`/api/setUtilityData.cgi`. The gateway **silently ignores writes** unless each
request's `U=` parameter is the `syset=NNNN` value from the previous response's
`Page-Id` header; the tool chains these for you and verifies by re-reading
`/api/UtilitySettings.xml`.

The gateway has no authentication and speaks plain HTTP, so only use this on a
trusted LAN. Tested against one gateway/firmware; the protocol was
reverse-engineered from the web UI, so other firmware may differ.
Use at your own risk - this overwrites your gateway's rate settings.

## Tests

```sh
python3 -m unittest discover tests
```

## License

MIT
