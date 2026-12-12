# Shared rollback support for install-web.sh and the supervised updater.
# The caller holds the install lock and owns the temporary workspace.

snapshot_panel() {
    local backup=$1 panel_dir=$2 state_dir=$3 unit_path=$4
    local entry
    mkdir -p -- "$backup"/{panel,state,units} || return
    for entry in "$panel_dir"/*.py "$panel_dir"/*.sh "$panel_dir"/{static,quic-venv}; do
        if [[ -e "$entry" || -L "$entry" ]]; then
            cp -a -- "$entry" "$backup/panel/" || return
        fi
    done
    for entry in "$state_dir"/{token,http.env,revision}; do
        if [[ -e "$entry" || -L "$entry" ]]; then
            cp -a -- "$entry" "$backup/state/" || return
        fi
    done
    for entry in "$unit_path" "${unit_path%/*}"/paqet-game-{wireguard,openvpn}.service "${unit_path%/*}"/xray-paqet-panel.service; do
        if [[ -e "$entry" || -L "$entry" ]]; then
            cp -a -- "$entry" "$backup/units/" || return
        fi
    done

    if [[ -n ${resume_binary:-} ]]; then
        snapshot_resume "$backup" "${unit_path%/*}/pqresume@.service" "$state_dir" || return
    fi
    local active=no enabled
    if systemctl is-active --quiet "${unit_path##*/}"; then
        active=yes
    fi
    enabled=$(systemctl is-enabled "${unit_path##*/}" 2>/dev/null) || true
    printf '%s\n%s\n' "$active" "$enabled" > "$backup/service-state"
}

restore_item() {
    local source=$1 destination=$2 discarded=$3
    if [[ -e "$destination" || -L "$destination" ]]; then
        mv -- "$destination" "$discarded" || return
    fi
    if [[ -e "$source" || -L "$source" ]]; then
        cp -a -- "$source" "$destination" || return
    fi
}

restore_panel() {
    local backup=$1 panel_dir=$2 state_dir=$3 unit_path=$4
    local service=${unit_path##*/} entry name active enabled
    local failed="$backup/failed"
    {
        read -r active
        read -r enabled
    } < "$backup/service-state" || return
    mkdir -p -- "$failed"/{panel,state,units} || return

    local running
    running=$(systemctl show --property=ActiveState --value "$service" 2>/dev/null) || running=
    case $running in
        active|activating|deactivating|reloading|refreshing)
            systemctl stop "$service" || return
            ;;
        "")
            if systemctl is-active --quiet "$service"; then
                systemctl stop "$service" || return
            fi
            ;;
    esac
    # Undo enablement before replacing the unit so systemd can remove its links.
    local current
    current=$(systemctl is-enabled "$service" 2>/dev/null) || true
    if [[ $current != "$enabled" && ( $current == enabled || $current == enabled-runtime ) ]]; then
        systemctl disable --no-reload "$service" || return
    fi

    for entry in "$panel_dir"/*.py "$panel_dir"/*.sh "$panel_dir"/{static,quic-venv}; do
        name=${entry##*/}
        restore_item "$backup/panel/$name" "$entry" "$failed/panel/$name" || return
    done
    # Restore a release file even if the failed installer deleted it.
    for entry in "$backup/panel"/*; do
        [[ -e "$entry" || -L "$entry" ]] || continue
        name=${entry##*/}
        if [[ ! -e "$panel_dir/$name" && ! -L "$panel_dir/$name" ]]; then
            cp -a -- "$entry" "$panel_dir/" || return
        fi
    done
    for entry in "$state_dir"/{token,http.env,revision}; do
        name=${entry##*/}
        restore_item "$backup/state/$name" "$entry" "$failed/state/$name" || return
    done
    for entry in "$unit_path" "${unit_path%/*}"/paqet-game-{wireguard,openvpn}.service "${unit_path%/*}"/xray-paqet-panel.service; do
        name=${entry##*/}
        restore_item "$backup/units/$name" "$entry" "$failed/units/$name" || return
    done

    restore_resume "$backup" "${unit_path%/*}/pqresume@.service" "$state_dir" || return
    if [[ $current != "$enabled" ]]; then
        case $enabled in
            enabled) systemctl enable --no-reload "$service" || return ;;
            enabled-runtime) systemctl enable --runtime --no-reload "$service" || return ;;
        esac
    fi
    systemctl daemon-reload || return
    if [[ $active == yes ]]; then
        systemctl restart "$service" || return
        verify_restored_panel "$backup" "$panel_dir" || return
    fi
}

verify_restored_panel() {
    local backup=$1 panel_dir=$2 attempt
    if [[ -f "$panel_dir/verify_install.py" ]]; then
        /usr/bin/python3 -B "$panel_dir/verify_install.py"
        return $?
    fi
    for attempt in {1..10}; do
        if curl --noproxy '*' -fsS --max-time 2 http://127.0.0.1:8765/ \
            -o "$backup/served.html" 2>/dev/null &&
            cmp -s "$backup/served.html" "$backup/panel/static/index.html"; then
            return 0
        fi
        sleep 1
    done
    return 1
}

# Save only release files. Pairing keys, per-customer policies and session
# state are never replaced during installation or rollback.
snapshot_resume() {
    local backup=$1 template=$2 state=$3 entry
    mkdir -p -- "$backup/resume" || return
    for entry in "$resume_binary" "$template" "$state/resume.sha256"; do
        if [[ -e $entry || -L $entry ]]; then
            cp -a -- "$entry" "$backup/resume/" || return
        fi
    done
}

restore_resume() {
    local backup=$1 template=$2 state=$3 entry
    [[ -d "$backup/resume" ]] || return 0
    mkdir -p -- "$backup/failed/resume" || return
    for entry in "$resume_binary" "$template" "$state/resume.sha256"; do
        restore_item "$backup/resume/${entry##*/}" "$entry" "$backup/failed/resume/${entry##*/}" || return
    done
}
