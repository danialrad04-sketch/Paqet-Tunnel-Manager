#!/usr/bin/env python3
"""Generate and validate private Xray VLESS profiles for operator-owned nodes."""

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "web"))
from xray_config import make_profiles


def xray_command(binary, *arguments):
    try:
        subprocess.run([binary, *arguments], capture_output=True, check=True, timeout=15)
    except (OSError, UnicodeError, subprocess.SubprocessError):
        raise ValueError(f"Xray command failed ({arguments[0]}). Check that Xray is installed and supports VLESS Encryption.") from None


def write_profiles(args):
    bundle = make_profiles(vars(args))
    receiver, client, links = (bundle[name] for name in ("receiver", "client", "links"))
    with tempfile.TemporaryDirectory(dir=args.output.parent, prefix=".xray-profiles-") as directory:
        staging = Path(directory)
        for filename, config in (("receiver.json", receiver), ("client.json", client)):
            path = staging / filename
            path.touch(mode=0o600)
            path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
            xray_command(args.xray, "run", "-test", "-c", str(path))
        link_file = staging / "subscription-links.txt"
        link_file.touch(mode=0o600)
        link_file.write_text("\n".join(links) + "\n", encoding="utf-8")
        args.output.mkdir(mode=0o700)
        try:
            staging.replace(args.output)
        except OSError:
            args.output.rmdir()
            raise
    return len(links)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", dest="nodes", action="append", required=True, help="public address of an owned Xray node; repeat as needed")
    parser.add_argument("--http-host", required=True, help="owned hostname in the HTTP request header")
    parser.add_argument("--path", default="/", help="HTTP request path (default: /)")
    parser.add_argument("--native-port", default=25565)
    parser.add_argument("--xor-port", default=24443)
    parser.add_argument("--listen", default="127.0.0.1", help="receiver listening address (default: 127.0.0.1)")
    parser.add_argument("--socks-port", default=10808, help="client local SOCKS5 port (default: 10808)")
    parser.add_argument("--probe-url", help="optional URL for selecting the fastest responding route")
    parser.add_argument("--xray", default="xray", help="path to the Xray executable")
    parser.add_argument("--output", type=Path, required=True, help="new private output directory")
    args = parser.parse_args()
    if args.output.exists() or args.output.is_symlink():
        parser.error("--output must be a new directory")
    try:
        count = write_profiles(args)
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print(f"Validated receiver.json, client.json, and {count} private links in {args.output}")


if __name__ == "__main__":
    main()
