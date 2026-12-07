#!/usr/bin/env python3
"""Configure a TED 5000 gateway's flat utility rate over its local HTTP API.

Mimics what the gateway's built-in Footprints settings page does. Standard
library only; Python 3.8+.

    ted5000_config.py show --host 192.168.x.x
    ted5000_config.py set  --host 192.168.x.x --rate 0.15 --tax 5.5 \
                           --fixed 12.50 --meter-read-day 3 [--dry-run]

Units sent to the gateway: rate in 1/100000 currency units per kWh,
tax percent and fixed monthly charge in 1/100.
"""
import argparse
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET


class TedError(Exception):
    pass


def _get(url, timeout):
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace"), r.headers
    except (urllib.error.URLError, OSError) as e:
        raise TedError(f"request failed: {url}: {e}") from e


def read_settings(host, timeout=10):
    body, _ = _get(f"http://{host}/api/UtilitySettings.xml", timeout)
    try:
        x = ET.fromstring(body)
    except ET.ParseError as e:
        raise TedError(f"bad XML from gateway: {e}") from e

    def text(path):
        el = x.find(path)
        return el.text.strip() if el is not None and el.text else None

    return {
        "meter_read_day": text("MeterReadDate"),
        "plan_type": text("PlanType"),
        "rate_raw": text("EnergyRates/Season1/Step1/TOU1"),
        "tax_raw": text("AdditionalCharges/Season1/Tax"),
        "fixed_raw": text("AdditionalCharges/Season1/FixedCharge"),
    }


def build_commands(rate, tax, fixed, meter_read_day, now_ms):
    """Return the ordered list of query strings for setUtilityData.cgi."""
    cmds = [
        f"FIELD=T&VALUE={now_ms}",
        "FIELD=NOSEASONS&VALUE=1",
        "FIELD=PLANTYPE&VALUE=0",
        f"FIELD=ER&SEASON=0&TIER=0&T1={round(rate * 100000)}&T2=0&T3=0&T4=0",
        f"FIELD=FIXEDCHARGE&VALUE={round(fixed * 100)}&SEASON=0",
        f"FIELD=TAX&VALUE={round(tax * 100)}&SEASON=0",
    ]
    if meter_read_day is not None:
        cmds.insert(2, f"FIELD=MRD&VALUE={meter_read_day}")
    cmds.append("FIELD=STOREUTIL&VALUE=saved")
    return cmds


def apply_commands(host, cmds, first_token, timeout=10):
    """Send commands, chaining the Page-Id 'syset=N' token as the next U=.

    The gateway silently ignores writes whose U= is not the token returned
    by the previous response.
    """
    u = first_token
    for q in cmds:
        body, headers = _get(f"http://{host}/api/setUtilityData.cgi?{q}&U={u}", timeout)
        m = re.search(r"syset=(\d+)", headers.get("Page-Id", "") or "")
        if m:
            u = m.group(1)
        yield q, body.strip(), u


def cmd_show(args):
    s = read_settings(args.host, args.timeout)
    rate = float(s["rate_raw"]) / 100000 if s["rate_raw"] else None
    print(f"meter read day : {s['meter_read_day']}")
    print(f"rate per kWh   : {rate}")
    print(f"tax percent    : {float(s['tax_raw']) / 100 if s['tax_raw'] else None}")
    print(f"fixed monthly  : {float(s['fixed_raw']) / 100 if s['fixed_raw'] else None}")
    return 0


def _ask(prompt, cast, default=None):
    while True:
        raw = input(f"{prompt}" + (f" [{default}]" if default is not None else "") + ": ").strip()
        if not raw and default is not None:
            return default
        try:
            return cast(raw)
        except ValueError:
            print("  invalid value, try again")


def cmd_set(args):
    if args.rate is None:  # interactive mode
        if not sys.stdin.isatty():
            raise TedError("--rate is required when not running interactively")
        args.rate = _ask("Flat rate per kWh (e.g. 0.15)", float)
        args.tax = _ask("Tax percent", float, 0.0)
        args.fixed = _ask("Fixed monthly charge", float, 0.0)
        d = _ask("Meter read day 1-31 (blank = leave unchanged)", lambda v: int(v) if v else None, None)
        args.meter_read_day = d
        print(f"\nAbout to set {args.host}: rate={args.rate}/kWh tax={args.tax}% "
              f"fixed={args.fixed}/month meter-read-day={d or 'unchanged'}")
        if input("Apply? [y/N] ").strip().lower() != "y":
            print("aborted")
            return 1
    now_ms = int(time.time() * 1000)
    cmds = build_commands(args.rate, args.tax, args.fixed, args.meter_read_day, now_ms)
    if args.dry_run:
        for q in cmds:
            print(f"would send: {q}")
        return 0
    for q, body, _ in apply_commands(args.host, cmds, now_ms, args.timeout):
        print(f"{q} -> {body}")
    time.sleep(3)
    s = read_settings(args.host, args.timeout)
    want = {
        "rate_raw": str(round(args.rate * 100000)),
        "tax_raw": str(round(args.tax * 100)),
        "fixed_raw": str(round(args.fixed * 100)),
    }
    if args.meter_read_day is not None:
        want["meter_read_day"] = str(args.meter_read_day)
    bad = {k: (s[k], v) for k, v in want.items() if s[k] != v}
    if bad:
        for k, (got, w) in bad.items():
            print(f"MISMATCH {k}: gateway has {got}, wanted {w}", file=sys.stderr)
        return 1
    print("verified: gateway settings match")
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = p.add_subparsers(dest="command", required=True)
    for name in ("show", "set"):
        sp = sub.add_parser(name)
        sp.add_argument("--host", help="gateway address, e.g. 192.168.x.x (prompted if omitted)")
        sp.add_argument("--timeout", type=float, default=10)
    sub.choices["show"].set_defaults(func=cmd_show)
    sp = sub.choices["set"]
    sp.set_defaults(func=cmd_set)
    sp.add_argument("--rate", type=float, help="flat rate per kWh, e.g. 0.15 (omit for interactive prompts)")
    sp.add_argument("--tax", type=float, default=0.0, help="tax percent (default 0)")
    sp.add_argument("--fixed", type=float, default=0.0, help="fixed monthly charge (default 0)")
    sp.add_argument("--meter-read-day", type=int, choices=range(1, 32), metavar="1-31",
                    help="day of month the utility reads the meter (default: leave unchanged)")
    sp.add_argument("--dry-run", action="store_true", help="print requests without sending")
    args = p.parse_args(argv)
    try:
        if not args.host:
            if not sys.stdin.isatty():
                raise TedError("--host is required when not running interactively")
            args.host = input("Gateway address (e.g. 192.168.x.x): ").strip()
        return args.func(args)
    except TedError as e:
        print(f"error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
