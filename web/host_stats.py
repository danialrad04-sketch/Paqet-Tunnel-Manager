"""Read-only network and resource telemetry for the host page."""

import json
import os
import shutil
import time
from pathlib import Path

from panel_common import run

PROC = Path("/proc")


def cpu_ticks(lines):
    return [int(value) for value in lines[0].split()[1:9]]


def memory_bytes(lines):
    memory = {}
    for line in lines:
        if line.startswith(("MemTotal:", "MemAvailable:")):
            name, value, *_ = line.split()
            memory[name.removesuffix(":")] = int(value) * 1024
    return memory


def interface_counters(lines):
    interfaces = {}
    for line in lines[2:]:
        device, separator, counters = line.partition(":")
        device = device.strip()
        if not separator or device == "lo":
            continue
        fields = counters.split()
        interfaces[device] = [int(fields[0]), int(fields[8])]
    return interfaces


def read_sample(filename, parser, default):
    try:
        return parser((PROC / filename).read_text().splitlines())
    except (OSError, ValueError, IndexError):
        return default


def system_sample():
    return {
        "cpu": read_sample("stat", cpu_ticks, []),
        "memory": read_sample("meminfo", memory_bytes, {}),
        "interfaces": read_sample("net/dev", interface_counters, {}),
        "time": time.monotonic(),
    }


def host_report(demo):
    if demo:
        return {
            "kernel": "Linux · demo",
            "uptime": 104520,
            "disk": [16000000000, 5000000000],
            "interfaces": [
                {
                    "name": "eth0",
                    "state": "UP",
                    "mtu": 1500,
                    "addresses": ["192.0.2.10/24"],
                }
            ],
            "routes": [
                {
                    "destination": "default",
                    "gateway": "192.0.2.1",
                    "interface": "eth0",
                    "metric": 100,
                }
            ],
            "listeners": [["tcp", "0.0.0.0:8765"], ["udp", "192.0.2.10:5353"]],
            "dns": ["192.0.2.53"],
        }
    interfaces = json.loads(run("ip", "-j", "address", "show").stdout)
    routes = json.loads(run("ip", "-j", "route", "show", "table", "main").stdout)
    sockets = run("ss", "-H", "-lntu").stdout.splitlines()
    disk = shutil.disk_usage("/")
    dns = Path("/etc/resolv.conf").read_text().splitlines()
    return {
        "kernel": os.uname().release,
        "uptime": int(float(Path("/proc/uptime").read_text().split()[0])),
        "disk": [disk.total, disk.used],
        "interfaces": [
            {
                "name": item["ifname"],
                "state": item.get("operstate", ""),
                "mtu": item.get("mtu"),
                "addresses": [
                    f"{addr['local']}/{addr['prefixlen']}"
                    for addr in item.get("addr_info", [])
                    if "local" in addr and "prefixlen" in addr
                ],
            }
            for item in interfaces[:128]
        ],
        "routes": [
            {
                "destination": item.get("dst", "default"),
                "gateway": item.get("gateway", ""),
                "interface": item.get("dev", ""),
                "metric": item.get("metric", ""),
            }
            for item in routes[:256]
        ],
        "listeners": [
            [cols[0], cols[4]]
            for cols in (line.split() for line in sockets[:256])
            if len(cols) >= 6
        ],
        "dns": [
            line.split()[1]
            for line in dns
            if line.startswith("nameserver ") and len(line.split()) >= 2
        ],
    }
