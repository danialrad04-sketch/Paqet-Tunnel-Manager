#!/bin/bash
set -euo pipefail

usage() {
    cat <<'EOF'
Usage:
  sudo bash install-web.sh   # downloads the bundled core version if missing
  sudo bash install-web.sh --public-http
  sudo bash install-web.sh --local-http
  sudo bash install-web.sh --public-http --with-quic
  sudo bash install-web.sh --core /path/to/paqet --sha256 SHA256
  sudo bash install-web.sh --core-url https://example.org/paqet.tar.gz --sha256 SHA256
EOF
}

core=
url=
checksum=
listen=
with_quic=no
panel_dir=/opt/paqet-panel
resume_binary=/usr/local/bin/paqet-resume
resume_config=/etc/paqet-continuity
legacy_rollback=no
state_dir=/etc/paqet-panel
unit_path=/etc/systemd/system/paqetpanel.service
rollback_pending=no
shared_lock=no

parse_options() {
    while (($#)); do
        case $1 in
            --public-http) listen=0.0.0.0; shift ;;
            --local-http) listen=127.0.0.1; shift ;;
            --with-quic) with_quic=yes; shift ;;
            --core|--core-url|--sha256)
                [[ $# -ge 2 ]] || { usage >&2; exit 2; }
                case $1 in
                    --core) core=$2 ;;
                    --core-url) url=$2 ;;
                    --sha256) checksum=$2 ;;
                esac
                shift 2 ;;
            --help|-h) usage; exit ;;
            *) usage >&2; exit 2 ;;
        esac
    done
}

check_host() {
    [[ $EUID == 0 ]] || { echo 'Run the installer with sudo.' >&2; exit 1; }
    [[ -d /run/systemd/system && -x /usr/bin/apt-get ]] ||
        { echo 'This installer requires Debian/Ubuntu with systemd.' >&2; exit 1; }
    local lock=/run/lock/paqet-panel-install.lock
    if [[ ${PAQET_INSTALL_LOCK_HELD:-0} == 1 && /proc/self/fd/9 -ef $lock ]]; then
        shared_lock=yes
    else
        exec 9>"$lock"
    fi
    flock -n 9 || { echo 'A Paqet Panel installation is already running.' >&2; exit 1; }
}

select_core() {
    local version architecture
    if [[ -n $url || -n $core ]]; then
        [[ $checksum =~ ^[a-fA-F0-9]{64}$ ]] ||
            { echo 'Provide the expected SHA-256 for the selected core.' >&2; exit 2; }
        [[ -z $url || ( $url == https://* && -z $core ) ]] ||
            { echo 'Use one core source and an HTTPS download URL.' >&2; exit 2; }
    fi
    if [[ -z $core && -z $url && ! -x /usr/local/bin/paqet ]]; then
        version=v1.0.0-alpha.21
        case "$(dpkg --print-architecture)" in
            amd64) architecture=amd64; checksum=4f2f69e0493746726598485ef18df43372470a1514f8021594137e522f0f4fc7 ;;
            arm64) architecture=arm64; checksum=be5c7b35a0a93832063e1dc7fddeb76d4597fb9de76abdfdf7b8574b775e3885 ;;
            *) echo 'Automatic core installation supports amd64 and arm64. Use --core with --sha256 for other architectures.' >&2
               exit 1 ;;
        esac
        url="https://github.com/hanselime/paqet/releases/download/$version/paqet-linux-$architecture-$version.tar.gz"
    fi
}

install_dependencies() {
    export DEBIAN_FRONTEND=noninteractive
    /usr/bin/apt-get update
    /usr/bin/apt-get install -y python3 python3-yaml python3-dnspython python3-cryptography libpcap-dev iptables iproute2 iputils-ping procps wireguard-tools openvpn curl ca-certificates certbot git
}

install_core() {
    if [[ -n $url || -n $core ]]; then
        if [[ -n $url ]]; then
            curl --fail --silent --show-error --location --retry 2 --proto '=https' --proto-redir '=https' \
                --max-time 120 --max-filesize 67108864 --output "$staging/input" -- "$url"
        else
            cp -- "$core" "$staging/input"
        fi
        printf '%s  %s\n' "${checksum,,}" "$staging/input" | sha256sum --check --status ||
            { echo 'Core SHA-256 verification failed.' >&2; exit 1; }
        /usr/bin/python3 - "$staging/input" "$staging/paqet" <<'PY'
import shutil
import sys
import tarfile
from pathlib import Path

source, target = map(Path, sys.argv[1:])
with source.open("rb") as stream:
    if stream.read(4) == b"\x7fELF":
        shutil.copyfile(source, target)
    else:
        with tarfile.open(source, "r:gz") as archive:
            choices = [entry for entry in archive if entry.isfile() and
                       (Path(entry.name).name == "paqet" or Path(entry.name).name.startswith(
                           ("paqet-linux-", "paqet_linux_")))]
            if len(choices) != 1 or not 1 <= choices[0].size <= 64 * 1024 * 1024:
                sys.exit("Archive must contain exactly one Paqet executable.")
            with archive.extractfile(choices[0]) as binary, target.open("wb") as output:
                if binary.read(4) != b"\x7fELF":
                    sys.exit("The selected core is not a Linux ELF executable.")
                binary.seek(0)
                shutil.copyfileobj(binary, output)
PY
        chmod 0755 "$staging/paqet"
        timeout 10 "$staging/paqet" version
        if [[ -e /usr/local/bin/paqet ]] && ! cmp -s "$staging/paqet" /usr/local/bin/paqet; then
            echo 'A different core is already installed. Select the same core or update it separately.' >&2
            exit 1
        fi
        if [[ ! -e /usr/local/bin/paqet ]]; then
            install -m 0755 "$staging/paqet" /usr/local/bin/paqet
        fi
    fi
}

quic_environment_ready() {
    "$1" -c 'from importlib.metadata import version; import aioquic, dns, yaml; assert version("aioquic") == "1.9.2"'
}

configure_python() {
    local quic_python
    panel_python=/usr/bin/python3
    quic_python=$panel_dir/quic-venv/bin/python
    if [[ $with_quic == yes ]]; then
        /usr/bin/apt-get install -y python3-venv
        if [[ -x $quic_python ]]; then
            if ! quic_environment_ready "$quic_python"; then
                "$quic_python" -m pip --disable-pip-version-check install --only-binary=:all: 'aioquic==1.9.2'
            fi
        else
            /usr/bin/python3 -m venv --system-site-packages "$staging/quic-venv"
            "$staging/quic-venv/bin/python" -m pip --disable-pip-version-check install --only-binary=:all: 'aioquic==1.9.2'
            mv -T -- "$staging/quic-venv" "$panel_dir/quic-venv"
        fi
    fi
    if [[ -x $quic_python ]]; then
        if ! quic_environment_ready "$quic_python"; then
            echo 'The QUIC environment is incomplete. Run the installer again with --with-quic.' >&2
            exit 1
        fi
        panel_python=$quic_python
    fi
}

install_panel_files() {
    install -d -m 0755 "$panel_dir/static/fonts"
    install -d -m 0700 "$state_dir"
    install -m 0644 "$source_dir"/web/*.py "$panel_dir/"
    install -m 0755 "$source_dir"/web/{install-transaction,packet-rules,update-panel,vpn-firewall}.sh "$panel_dir/"
    install -m 0644 "$source_dir"/web/static/dns-check.py "$source_dir"/web/static/activation-core.webp "$source_dir"/web/static/*.html "$source_dir"/web/static/*.css "$source_dir"/web/static/*.js "$panel_dir/static/"
    install -m 0644 "$source_dir"/web/static/fonts/* "$panel_dir/static/fonts"/
    if [[ ! -e "$state_dir/token" ]]; then
        (umask 077; /usr/bin/python3 -c 'import secrets; print(secrets.token_urlsafe(40))' > "$state_dir/token")
    fi

    if [[ -n $listen ]]; then
        (umask 077; printf 'PAQET_HTTP_BIND=%s\n' "$listen" > "$state_dir/http.env")
    fi
}

start_service() {
    cat > "$unit_path" <<UNIT
[Unit]
Description=Paqet local web administration
After=network.target

[Service]
Type=exec
EnvironmentFile=-$state_dir/http.env
EnvironmentFile=-$state_dir/proxy.env
ExecStart=$panel_python $panel_dir/panel.py
Restart=on-failure
RestartSec=3
UMask=0077
NoNewPrivileges=yes
PrivateTmp=yes
ProtectHome=yes

[Install]
WantedBy=multi-user.target
UNIT

    install -m 0644 "$source_dir"/web/paqet-game-{wireguard,openvpn}.service "${unit_path%/*}/"
    install -m 0644 "$source_dir"/web/xray-paqet-panel.service "${unit_path%/*}/"
    systemctl daemon-reload
    systemctl enable --now certbot.timer
    systemctl enable paqetpanel.service
    systemctl restart paqetpanel.service
    systemctl is-active --quiet paqetpanel.service
    /usr/bin/python3 -B "$source_dir/web/verify_install.py"
}

record_revision() {
    local release_revision revision_file repository_root extra_files
    local -a repo_git=(git -C "$source_dir" -c "safe.directory=$source_dir")
    release_revision=$("${repo_git[@]}" rev-parse --verify HEAD 2>/dev/null || true)
    repository_root=$("${repo_git[@]}" rev-parse --show-toplevel 2>/dev/null || true)
    extra_files=$("${repo_git[@]}" ls-files --others --exclude-standard -- web core/continuity 2>/dev/null || true)
    if [[ $release_revision =~ ^[a-f0-9]{40}$ && $repository_root == "$source_dir" && -z $extra_files ]] &&
        "${repo_git[@]}" diff --quiet HEAD -- install-web.sh web core/continuity; then
        revision_file=$(mktemp "$state_dir/.revision.XXXXXX")
        printf '%s\n' "$release_revision" > "$revision_file"
        mv -f -- "$revision_file" "$state_dir/revision"
    else
        rm -f -- "$state_dir/revision"
    fi
}

print_connection() {
    local panel_address
    if [[ -f "$state_dir/http.env" ]] &&
            grep -Fxq 'PAQET_HTTP_BIND=0.0.0.0' "$state_dir/http.env"; then
        panel_address=$(ip -4 -o address show scope global | awk 'NR == 1 {split($4,a,"/"); print a[1]}')
        echo "Paqet Panel installed at http://${panel_address:-SERVER_IPV4}:8765"
        echo 'If the host uses NAT, open this port on its public address.'
    else
        echo 'Paqet Panel installed at http://127.0.0.1:8765'
        echo 'From your computer: ssh -N -L 8765:127.0.0.1:8765 USER@SERVER'
    fi
    printf 'On the server, read the login token with: sudo cat %s/token\n' "$state_dir"
}

finish_install() {
    local code=$?
    trap - EXIT INT TERM
    if [[ $legacy_rollback == yes && $code != 0 ]]; then
        restore_resume "$staging/backup" "${unit_path%/*}/pqresume@.service" "$state_dir" &&
            systemctl daemon-reload || { echo "Inspect Resume backup in $staging" >&2; exit "$code"; }
    fi
    if [[ $rollback_pending == yes && $code != 0 ]]; then
        if restore_panel "$staging/backup" "$panel_dir" "$state_dir" "$unit_path"; then
            echo 'Panel installation failed. The previous installation state was restored.' >&2
        else
            echo "Rollback needs attention. Working files are in $staging." >&2
            exit "$code"
        fi
    fi
    rm -rf -- "$staging"
    exit "$code"
}

parse_options "$@"
check_host
select_core
source_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
[[ -f "$source_dir/web/panel.py" ]] ||
    { echo 'Missing panel files. Use bootstrap-web.sh for installation from GitHub.' >&2; exit 1; }
source "$source_dir/web/install-transaction.sh"
source "$source_dir/core/continuity/release.sh"
install_dependencies
/usr/bin/python3 -B "$source_dir/web/verify_install.py" --source-only
staging=$(mktemp -d)
trap finish_install EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

prepare_resume "$source_dir/core/continuity" "$staging/resume"
install_core
install -d -m 0755 "$panel_dir"
install -d -m 0700 "$state_dir"
if [[ $shared_lock != yes || ${PAQET_INSTALL_ROLLBACK_MANAGED:-0} != 1 ]]; then
    snapshot_panel "$staging/backup" "$panel_dir" "$state_dir" "$unit_path"
    rollback_pending=yes
elif [[ ${PAQET_RESUME_BACKUP:-0} != 1 ]]; then
    # An older self-updater only knows how to restore the web panel.
    snapshot_resume "$staging/backup" "${unit_path%/*}/pqresume@.service" "$state_dir"
    legacy_rollback=yes
fi
configure_python
install_panel_files
install_resume "$staging/resume" "$resume_binary" "${unit_path%/*}/pqresume@.service" "$resume_config" "$state_dir"
start_service
record_revision
rollback_pending=no
print_connection
# The verified panel is now committed. A failed live handover leaves the
# existing worker in charge and can be retried from its service card.
if [[ -d "$resume_config" ]]; then
    /usr/bin/python3 -B "$panel_dir/continuity.py" --activate-entries ||
        echo "Check pending Resume upgrades on the continuity page." >&2
fi
