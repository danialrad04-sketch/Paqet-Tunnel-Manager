#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname -- "$0")"
[[ $EUID = 0 && -d /run/systemd/system ]] || { echo "Run as root on a systemd host"; exit 1; }
exec 9>/run/lock/paqet-panel-install.lock
flock -n 9 || { echo "Panel installation in progress"; exit 1; }
source release.sh
source ../../web/install-transaction.sh
stage=$(mktemp -d)
resume_binary=/usr/local/bin/paqet-resume
unit=/etc/systemd/system/pqresume@.service
state=/etc/paqet-panel
rollback=no
finish() {
    local result=$?
    if [[ $rollback == yes ]]; then
        restore_resume "$stage/backup" "$unit" "$state" && systemctl daemon-reload || {
            echo "Inspect backup in $stage" >&2
            exit 1
        }
    fi
    rm -rf -- "$stage"
    exit "$result"
}
trap finish EXIT
prepare_resume "$PWD" "$stage/new"
[[ -d $state ]] || install -d -m 0700 "$state"
snapshot_resume "$stage/backup" "$unit" "$state"
rollback=yes
install_resume "$stage/new" "$resume_binary" "$unit" /etc/paqet-continuity "$state"
systemctl daemon-reload
rollback=no
echo "Resume v2 ready. Existing instances have not been restarted."
