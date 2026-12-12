#!/bin/bash
set -euo pipefail
umask 077

target=${1:-}
base=${2:-}
[[ $target =~ ^[a-f0-9]{40}$ && ( $base == unknown || $base =~ ^[a-f0-9]{40}$ ) ]] || exit 2
repository=https://github.com/danialrad04-sketch/Paqet-Tunnel-Manager.git
state=/etc/paqet-panel
panel=/opt/paqet-panel
resume_binary=/usr/local/bin/paqet-resume
unit=/etc/systemd/system/paqetpanel.service
stage=$(mktemp -d)
phase=download_failed
installed=no
backed_up=no
install_options=()
source "$(dirname -- "${BASH_SOURCE[0]}")/install-transaction.sh"

record() {
    /usr/bin/python3 - "$state" "$target" "$1" "$2" <<'PY'
import json
import os
from pathlib import Path
import sys
import tempfile
import time

directory, revision, status, phase = sys.argv[1:]
path = Path(directory) / "update.json"
with tempfile.NamedTemporaryFile(mode="w", dir=directory, delete=False) as out:
    json.dump({"status": status, "phase": phase, "revision": revision, "time": int(time.time())}, out)
    temporary = out.name
os.replace(temporary, path)
PY
}

finish() {
    local code=$?
    trap - EXIT INT TERM
    if [[ $installed == yes ]]; then
        record done complete || echo "Could not record update completion." >&2
    elif [[ $backed_up == yes ]]; then
        record running rollback || echo "Could not record rollback start." >&2
        if restore_panel "$stage/backup" "$panel" "$state" "$unit"; then
            record error rolled_back || echo "Could not record rollback completion." >&2
        else
            record error rollback_failed || true
            echo "Rollback needs attention. Working files are in $stage." >&2
            exit "$code"
        fi
    else
        record error "$phase" || true
    fi
    rm -rf -- "$stage"
    exit "$code"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
exec 9>/run/lock/paqet-panel-install.lock
if ! flock -n 9; then
    phase=busy
    exit 1
fi
record running download
current=unknown
if [[ -r "$state/revision" ]]; then
    candidate=$(cat -- "$state/revision")
    if [[ $candidate =~ ^[a-f0-9]{40}$ ]]; then
        current=$candidate
    fi
fi
if [[ $current != "$base" ]]; then
    phase=changed
    exit 1
fi

export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
timeout --kill-after=10s 180s git -c http.followRedirects=false clone --depth 64 --no-tags --single-branch --branch main -- "$repository" "$stage/checkout"
head=$(git -C "$stage/checkout" rev-parse HEAD)
if [[ $head != "$target" ]]; then
    phase=changed
    exit 1
fi
if [[ $base != unknown ]] && ! git -C "$stage/checkout" merge-base --is-ancestor "$base" "$target"; then
    if [[ $(git -C "$stage/checkout" rev-parse --is-shallow-repository) == true ]]; then
        timeout --kill-after=10s 180s git -C "$stage/checkout" -c http.followRedirects=false fetch --unshallow --no-tags origin main
    fi
    if ! git -C "$stage/checkout" merge-base --is-ancestor "$base" "$target"; then
        phase=diverged
        exit 1
    fi
fi

phase=backup_failed
snapshot_panel "$stage/backup" "$panel" "$state" "$unit"
if [[ -x "$panel/quic-venv/bin/python" ]]; then
    install_options=(--with-quic)
fi
backed_up=yes
record running install
PAQET_INSTALL_LOCK_HELD=1 PAQET_INSTALL_ROLLBACK_MANAGED=1 PAQET_RESUME_BACKUP=1 \
    bash "$stage/checkout/install-web.sh" "${install_options[@]}"
[[ $(cat "$state/revision") == "$target" ]]
installed=yes
