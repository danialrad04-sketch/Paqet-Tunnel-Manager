#!/usr/bin/env bash
# Install the panel and the optional sidecar. Never replace the active Paqet core.
set -euo pipefail
cd "$(dirname -- "$0")"
[[ $EUID = 0 && -d /run/systemd/system ]] || { echo "Run on Debian/Ubuntu with systemd using sudo."; exit 1; }
if [[ ! -x /usr/local/bin/paqet ]]; then
    echo "Install the base Paqet panel first with install-web.sh."
    exit 1
fi
bash install-web.sh
