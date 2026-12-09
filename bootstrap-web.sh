#!/bin/bash
set -euo pipefail

readonly repository=https://github.com/danialrad04-sketch/Paqet-Tunnel-Manager.git
readonly archive=https://codeload.github.com/danialrad04-sketch/Paqet-Tunnel-Manager/tar.gz/refs/heads/main

check_host() {
    if [[ $EUID != 0 ]]; then
        echo 'Run the installer as root or with sudo.' >&2
        exit 1
    fi
    if [[ ! -d /run/systemd/system || ! -x /usr/bin/apt-get ]]; then
        echo 'This installer requires Debian/Ubuntu with systemd.' >&2
        exit 1
    fi
}

prepare_downloader() {
    if command -v curl >/dev/null && command -v git >/dev/null &&
        [[ -s /etc/ssl/certs/ca-certificates.crt ]]; then
        return
    fi
    /usr/bin/apt-get update
    DEBIAN_FRONTEND=noninteractive /usr/bin/apt-get install -y curl git ca-certificates
}

download_release() {
    local destination=$1
    if GIT_TERMINAL_PROMPT=0 timeout --kill-after=10s 120s git clone \
        --depth 1 --no-tags --single-branch --branch main -- "$repository" "$destination/repo"; then
        return
    fi

    curl --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' \
        --connect-timeout 8 --max-time 120 --max-filesize 33554432 --output "$destination/panel.tar.gz" -- "$archive"
    mkdir "$destination/archive"
    tar -xzf "$destination/panel.tar.gz" -C "$destination/archive" \
        --strip-components=1 --no-same-owner --no-same-permissions
}

check_host
prepare_downloader
checkout=$(mktemp -d)
trap 'rm -rf -- "$checkout"' EXIT

if (($# == 0)); then
    set -- --public-http
fi
download_release "$checkout"
source_dir=$checkout/repo
[[ ! -d "$checkout/archive" ]] || source_dir=$checkout/archive
case ${1:-} in
    --telegram-iran|--telegram-outside)
        role=${1#--telegram-}
        [[ $# == 1 ]] || { echo 'Select one Telegram migration role.' >&2; exit 2; }
        bash "$source_dir/telegram/install.sh" migrate "$role" </dev/tty
        ;;
    --telegram-controller-update)
        [[ $# == 1 ]] || { echo 'Select one Telegram operation.' >&2; exit 2; }
        [[ -s /etc/paqet-telegram/config.json ]] || { echo 'Run --telegram-outside for initial setup.' >&2; exit 1; }
        bash "$source_dir/telegram/install.sh" controller migrate
        ;;
    --telegram-owner|--telegram-pairing-code|--telegram-retire-legacy)
        operation=${1#--telegram-}
        [[ $# == 1 ]] || { echo 'Select one Telegram operation.' >&2; exit 2; }
        bash "$source_dir/telegram/install.sh" "$operation" </dev/tty
        ;;
    *)
        bash "$source_dir/install-web.sh" "$@"
        ;;
esac
