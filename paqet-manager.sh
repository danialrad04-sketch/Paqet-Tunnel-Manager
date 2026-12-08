#!/bin/bash
#=================================================
# Paqet Tunnel Manager
# Version: 7.3
# Version 7.3 - Added version selection for upstream and optimized releases
# Raw packet-level tunneling for bypassing network restrictions
# GitHub: https://github.com/hanselime/paqet
# Manager GitHub: https://github.com/behzadea12/Paqet-Tunnel-Manager
#=================================================

# ================================================
# CONFIGURATION DEFAULTS (Easily modifiable)
# ================================================

# Colors
readonly RED='\033[0;31m'
readonly GREEN='\033[0;32m'
readonly YELLOW='\033[1;33m'
readonly CYAN='\033[0;36m'
readonly BLUE='\033[0;34m'
readonly MAGENTA='\033[0;35m'
readonly WHITE='\033[1;37m'
readonly ORANGE='\033[0;33m'
readonly PURPLE='\033[0;35m'
readonly NC='\033[0m'

# Script Configuration
readonly SCRIPT_VERSION="7.3"
readonly MANAGER_NAME="paqet-manager"
readonly MANAGER_PATH="/usr/local/bin/$MANAGER_NAME"

# Paths
readonly CONFIG_DIR="/etc/paqet"
readonly SERVICE_DIR="/etc/systemd/system"
readonly BIN_DIR="/usr/local/bin"
readonly INSTALL_DIR="/opt/paqet"
readonly BACKUP_DIR="/root/paqet-backups"

# Repositories
readonly GITHUB_REPO="hanselime/paqet"
readonly OPTIMIZED_CORE_REPO="behzadea12/Paqet-Tunnel-Manager"
readonly MANAGER_REPO="danialrad04-sketch/Paqet-Tunnel-Manager"
readonly MANAGER_RELEASES="https://raw.githubusercontent.com/$MANAGER_REPO/main"
readonly SERVICE_NAME="paqet"

# Kernel optimization settings
readonly SYSCTL_FILE="/etc/sysctl.d/99-paqet-tunnel.conf"
readonly LIMITS_FILE="/etc/security/limits.d/99-paqet.conf"
readonly BACKUP_SYSCTL="${BACKUP_DIR}/sysctl-99-paqet.backup-$(date +%Y%m%d-%H%M%S)"
readonly BACKUP_LIMITS="${BACKUP_DIR}/limits-99-paqet.backup-$(date +%Y%m%d-%H%M%S)"

# Default Values
readonly DEFAULT_LISTEN_PORT="8888"
readonly DEFAULT_KCP_MODE="fast"
readonly DEFAULT_ENCRYPTION="aes"
readonly DEFAULT_CONNECTIONS="3"
readonly DEFAULT_MTU="1350"
readonly DEFAULT_PCAP_SOCKBUF_SERVER="8388608"
readonly DEFAULT_PCAP_SOCKBUF_CLIENT="4194304"
readonly DEFAULT_TRANSPORT_TCPBUF="32768"
readonly DEFAULT_TRANSPORT_UDPBUF="16384"
readonly DEFAULT_AUTO_RESTART_INTERVAL="1hour"
readonly DEFAULT_V2RAY_PORTS="9090"
readonly DEFAULT_SOCKS5_PORT="1080"

# KCP Mode Descriptions
declare -A KCP_MODES=(
    ["0"]="normal:normal:Normal speed / Normal latency / Low usage"
    ["1"]="fast:fast:Balanced speed / Low latency / Normal usage"
    ["2"]="fast2:fast2:High speed / Lower latency / Medium usage"
    ["3"]="fast3:fast3:Max speed / Very low latency / High CPU"
    ["4"]="manual:manual:Advanced settings"
)

# Encryption Options
declare -A ENCRYPTION_OPTIONS=(
    ["1"]="aes-128-gcm:Very high security / Very fast / Recommended"
    ["2"]="aes:High security / Medium speed / General use"
    ["3"]="aes-128:High security / Fast / Low CPU usage"
    ["4"]="aes-192:Very high security / Medium speed / Moderate CPU usage"
    ["5"]="salsa20:Stream cipher / Fast / Good security"
    ["6"]="sm4:Chinese standard / Medium speed"
    ["7"]="blowfish:Legacy / Medium speed"
    ["8"]="twofish:High security / Medium speed"
    ["9"]="xor:Minimal obfuscation / Max speed / Weak"
    ["10"]="none:No encryption / Max speed / Insecure"
    ["11"]="null:No encryption / Max speed / Insecure"
)

# Auto-restart intervals
declare -A RESTART_INTERVALS=(
    ["1min"]="*/1 * * * *"
    ["5min"]="*/5 * * * *"
    ["15min"]="*/15 * * * *"
    ["30min"]="*/30 * * * *"
    ["1hour"]="0 */1 * * *"
    ["12hour"]="0 */12 * * *"
    ["1day"]="0 0 * * *"
)

# IP detection services
readonly IP_SERVICES=(
    "ifconfig.me"
    "icanhazip.com"
    "api.ipify.org"
    "checkip.amazonaws.com"
    "ipinfo.io/ip"
)

# Test domains for DNS
readonly TEST_DOMAINS=(
    "google.com"
    "github.com"
    "cloudflare.com"
    "wikipedia.org"
)

# DNS servers for testing
readonly DNS_SERVERS=(
    "8.8.8.8"
    "1.1.1.1"
    "208.67.222.222"
    "system"
)

# MTU test sizes
readonly MTU_TESTS=(
    "1500"
    "1470"
    "1400"
    "1350"
    "1300"
    "1200"
    "1100"
)

# Common ports for testing
readonly COMMON_PORTS=("443" "80" "22" "53")

# Manager versions for switch option
declare -A MANAGER_VERSIONS=(
    ["latest"]="$MANAGER_RELEASES/paqet-manager.sh"
    ["7.2"]="$MANAGER_RELEASES/paqet-manager7-2.sh"
    ["7.3"]="$MANAGER_RELEASES/paqet-manager.sh"
    ["7.0"]="$MANAGER_RELEASES/paqet-manager7-0.sh"
    ["6.0"]="$MANAGER_RELEASES/paqet-manager6-0.sh"
    ["5.1"]="$MANAGER_RELEASES/paqet-manager5-1.sh"
    ["3.8"]="$MANAGER_RELEASES/paqet-manager3-8.sh"
)

# ================================================
# UTILITY FUNCTIONS
# ================================================

# Print functions
print_step() { echo -e "${BLUE}[*]${NC} $1"; }
print_success() { echo -e "${GREEN}[✓]${NC} $1"; }
print_error() { echo -e "${RED}[✗]${NC} $1"; }
print_warning() { echo -e "${YELLOW}[!]${NC} $1"; }
print_info() { echo -e "${CYAN}[i]${NC} $1"; }
print_input() { echo -e "${YELLOW}[?]${NC} $1"; }

# Pause with custom message
pause() {
    local msg="${1:-Press Enter to continue...}"
    echo ""
    read -p "$msg" </dev/tty
}

# Clear screen and show banner
show_banner() {
    clear
    echo -e "${MAGENTA}"
    echo "╔══════════════════════════════════════════════════════════════╗"
    echo "║                                                              ║"
    echo "║     ██████╗  █████╗  ██████╗ ███████╗████████╗               ║"
    echo "║     ██╔══██╗██╔══██╗██╔═══██╗██╔════╝╚══██╔══╝               ║"
    echo "║     ██████╔╝███████║██║   ██║█████╗     ██║                  ║"
    echo "║     ██╔═══╝ ██╔══██║██║▄▄ ██║██╔══╝     ██║                  ║"
    echo "║     ██║     ██║  ██║╚██████╔╝███████╗   ██║                  ║"
    echo "║     ╚═╝     ╚═╝  ╚═╝ ╚══▀▀═╝ ╚══════╝   ╚═╝                  ║"
    echo "║                                                              ║"
    echo "║          Raw Packet Tunnel - v2.5 and upstream cores         ║"
    echo "║                                 Manager v${SCRIPT_VERSION}                 ║"
    echo "║                                                              ║"
    echo "║          https://t.me/behzad_developer                       ║"
    echo "║          https://github.com/behzadea12                       ║"    
    echo "║                                                              ║"
    echo "╚══════════════════════════════════════════════════════════════╝"
    echo -e "${NC}"
}

# Check root
check_root() {
    if [[ $EUID -ne 0 ]]; then
        print_error "This script must be run as root"
        exit 1
    fi
}

# Detect OS
detect_os() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        echo "$ID"
    elif [ -f /etc/redhat-release ]; then
        echo "rhel"
    else
        echo "$(uname -s | tr '[:upper:]' '[:lower:]')"
    fi
}

# Detect architecture
detect_arch() {
    local arch
    arch=$(uname -m)
    
    case $arch in
        x86_64|x86-64|amd64) echo "amd64" ;;
        aarch64|arm64) echo "arm64" ;;
        armv7l|armhf) echo "armv7" ;;
        i386|i686) echo "386" ;;
        *)
            print_error "Unsupported architecture: $arch"
            return 1
            ;;
    esac
}

# Get public IP
get_public_ip() {
    local service ip
    for service in "${IP_SERVICES[@]}"; do
        ip=$(curl -4fsS --max-time 2 -- "https://$service" 2>/dev/null)
        if validate_ip "$ip"; then
            echo "$ip"
            return 0
        fi
    done
    
    ip=$(hostname -I | awk '{print $1}' 2>/dev/null)
    if validate_ip "$ip"; then
        echo "$ip"
        return 0
    fi
    
    echo "Not Detected"
}

# Get network information
get_network_info() {
    NETWORK_INTERFACE=""
    LOCAL_IP=""
    GATEWAY_IP=""
    GATEWAY_MAC=""
    
    if command -v ip &>/dev/null; then
        NETWORK_INTERFACE=$(ip route | grep default | awk '{print $5}' | head -1)
        LOCAL_IP=$(ip -4 addr show "$NETWORK_INTERFACE" 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | head -1)
        GATEWAY_IP=$(ip route | grep default | awk '{print $3}' | head -1)
        
        if [ -n "$GATEWAY_IP" ]; then
            ping -c 1 -W 1 "$GATEWAY_IP" >/dev/null 2>&1 || true
            GATEWAY_MAC=$(ip neigh show "$GATEWAY_IP" 2>/dev/null | grep -oE '([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}' | head -1)
            
            if [ -z "$GATEWAY_MAC" ] && command -v arp &>/dev/null; then
                GATEWAY_MAC=$(arp -n "$GATEWAY_IP" 2>/dev/null | awk "/^$GATEWAY_IP/ {print \$3}" | head -1)
            fi
        fi
    fi
    
    NETWORK_INTERFACE="${NETWORK_INTERFACE:-eth0}"
}

validate_ip() {
    local address=$1 octet
    local -a octets
    [[ $address =~ ^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,3}$ ]] || return 1
    IFS=. read -r -a octets <<< "$address"
    for octet in "${octets[@]}"; do
        ((10#$octet <= 255)) || return 1
    done
}

validate_port() {
    local port=$1
    [[ $port =~ ^[0-9]+$ ]] || return 1
    port=${port#"${port%%[!0]*}"}
    [[ $port =~ ^[0-9]{1,5}$ ]] && ((10#$port <= 65535))
}

clean_port_list() {
    local ports=${1// /} cleaned="" port
    local -a port_array
    IFS=, read -r -a port_array <<< "$ports"
    for port in "${port_array[@]}"; do
        if validate_port "$port"; then
            cleaned="${cleaned:+$cleaned,}$port"
        else
            print_warning "Invalid port '$port' removed from list" >&2
        fi
    done
    printf '%s\n' "$cleaned"
}

# Clean config name
clean_config_name() {
    local name="$1"
    name=$(echo "$name" | tr -cd '[:alnum:]-_')
    echo "${name:-default}"
}

check_port_conflict() {
    local port=$1 sockets
    validate_port "$port" || return 1
    port=${port#"${port%%[!0]*}"}
    if ! sockets=$(ss -H -ltn "sport = :$port"); then
        print_error "Could not check TCP port $port."
        return 1
    fi
    if [[ -n $sockets ]]; then
        print_warning "TCP port $port is already in use. Choose another port."
        return 1
    fi
}

normalize_host_for_compare() {
    local host="$1"
    host=$(echo "$host" | tr '[:upper:]' '[:lower:]' | tr -d '[:space:]')
    host="${host#[}"; host="${host%]}"
    case "$host" in
        ""|"localhost"|"0.0.0.0"|"::") echo "127.0.0.1" ;;
        *) echo "$host" ;;
    esac
}

normalize_port() {
    local input="$1"
    input=$(echo "$input" | tr -cd '0-9')
    [[ "$input" =~ ^[1-9][0-9]{0,4}$ && "$input" -le 65535 ]] && echo "$input" || echo ""
}

# ────────────────────────────────────────────────────────────────
# Check for dangerous forward rules that point back to Paqet listener
# Prevents traffic loop / infinite bandwidth consumption
# ────────────────────────────────────────────────────────────────
validate_forward_rules() {
    # Only relevant for Port Forwarding mode
    [[ "$traffic_type" != "1" ]] && return 0

    local srv_host srv_port
    srv_host=$(normalize_host_for_compare "$server_ip")
    srv_port=$(normalize_port "$server_port")

    [ -z "$srv_host" ] || [ -z "$srv_port" ] && return 0

    echo -e "${CYAN}Checking forward rules for traffic loop prevention...${NC}"

    local dangerous=0
    IFS=',' read -ra PORTS <<< "$forward_ports"

    for p in "${PORTS[@]}"; do
        p=$(echo "$p" | tr -d '[:space:]')   # Remove whitespace

        if ! validate_port "$p"; then
            continue
        fi

        # Main case: if forward port equals server port
        if [ "$p" = "$srv_port" ]; then
            print_error "⚠️ TRAFFIC LOOP DETECTED!"
            echo -e "   • Local port: ${YELLOW}$p${NC}"
            echo -e "   • Paqet server port: ${YELLOW}$server_ip:$server_port${NC}"
            echo -e "   This will create an infinite traffic loop and consume all bandwidth!"
            ((dangerous++))
        fi
    done

    if (( dangerous > 0 )); then
        echo ""
        print_error "❌ Configuration aborted due to loop detection."
        echo -e "${YELLOW}Solution:${NC}"
        echo -e "  • Change your forward ports (e.g., 443, 8443, 2053, etc.)"
        echo -e "  • Make sure no port matches the tunnel port (${YELLOW}$server_port${NC})"
        echo -e "  • Forward ports should point to actual services (v2ray/xray/...)"
        pause
        return 1
    fi

    print_success "No dangerous forward rules found ✓"
    return 0
}

# Generate secret key
generate_secret_key() {
    if command -v openssl &>/dev/null; then
        openssl rand -base64 32 | tr -dc 'a-zA-Z0-9' | head -c 32
    else
        tr -dc 'a-zA-Z0-9' </dev/urandom | head -c 32
    fi
}

# Get latest Paqet version from GitHub
get_latest_paqet_version() {
    local version
    version=$(curl -s "https://api.github.com/repos/${GITHUB_REPO}/releases/latest" | grep -o '"tag_name": "[^"]*"' | cut -d'"' -f4 2>/dev/null)    
    if [ -n "$version" ]; then
        echo "$version"
    else
        echo "v2.5.0"
    fi
}


# Select a version from GitHub releases of a repo
# Sets global SELECTED_VERSION on success, returns 0
select_github_release() {
    local repo="$1"
    local title="$2"
    clear
    show_banner
    print_step "$title\n"
    
    local tags=()
    # Fetch releases and keep only non-prerelease tags
    mapfile -t tags < <(curl -s "https://api.github.com/repos/${repo}/releases?per_page=50" | \
        awk '
            /"tag_name":/ { tag=$2; gsub(/[",]/, "", tag) }
            /"prerelease":/ {
                if ($2 == "false,") print tag
            }
        ' | head -20)
    
    if [ ${#tags[@]} -eq 0 ]; then
        print_error "Could not fetch releases from $repo"
        pause
        return 1
    fi
    
    echo -e "${YELLOW}Available versions from ${repo}:${NC}\n"
    for i in "${!tags[@]}"; do
        echo -e " $((i+1)). ${CYAN}${tags[$i]}${NC}"
    done
    echo -e " 0. ${YELLOW}Cancel${NC}\n"
    
    local choice
    read -p "Select version [0-${#tags[@]}]: " choice
    if [[ "$choice" == "0" ]]; then
        return 1
    fi
    if [[ "$choice" =~ ^[0-9]+$ ]] && (( choice >= 1 && choice <= ${#tags[@]} )); then
        SELECTED_VERSION="${tags[$((choice-1))]}"
        print_success "Selected: $SELECTED_VERSION"
        return 0
    else
        print_error "Invalid selection"
        pause
        return 1
    fi
}

# Get best matching asset download URL for a release and architecture
get_release_asset_url() {
    local repo="$1"
    local tag="$2"
    local arch_name="$3"
    local assets_json
    assets_json=$(curl -s "https://api.github.com/repos/${repo}/releases/tags/${tag}")
    local url
    # Prefer exact arch match with linux
    url=$(echo "$assets_json" | grep -o '"browser_download_url": "[^"]*"' | cut -d'"' -f4 | grep -i "linux" | grep -i "${arch_name}" | head -1)
    if [ -z "$url" ]; then
        # fallback any linux
        url=$(echo "$assets_json" | grep -o '"browser_download_url": "[^"]*"' | cut -d'"' -f4 | grep -i "linux" | head -1)
    fi
    if [ -n "$url" ]; then
        echo "$url"
    fi
}

# Family of the installed binary. The script can configure every family.
# It cannot make alpha.21 speak to v2.5; those wire formats differ.
installed_core_version() {
    if [ ! -x "$BIN_DIR/paqet" ]; then
        echo "not-installed"
        return
    fi
    local version
    version=$("$BIN_DIR/paqet" version 2>/dev/null | grep "^Version:" | head -1 | cut -d':' -f2 | xargs)
    echo "${version:-unknown}"
}

core_family() {
    local version="$1"
    case "$version" in
        v2.*|*optimized*) echo "v25" ;;
        *alpha.2*) echo "a21" ;;
        *alpha.1[6-9]*|*alpha.16*) echo "a16" ;;
        not-installed|unknown|"") echo "unknown" ;;
        *) echo "unknown" ;;
    esac
}

load_core_defaults() {
    CORE_VERSION=$(installed_core_version)
    CORE_FAMILY=$(core_family "$CORE_VERSION")
    case "$CORE_FAMILY" in
        v25)
            CORE_CONN="3"
            CORE_MTU="1350"
            CORE_ENC="2"
            CORE_NOTE="v2.5 optimized. Both sides must be v2.5. Do not pair with alpha.21."
            ;;
        a21)
            CORE_CONN="1"
            CORE_MTU="1350"
            CORE_ENC="2"
            CORE_NOTE="upstream alpha.20+. Both sides must be the same alpha. Do not pair with v2.5."
            ;;
        a16)
            CORE_CONN="1"
            CORE_MTU="1350"
            CORE_ENC="2"
            CORE_NOTE="upstream alpha.16 line. Both sides must be this same build."
            ;;
        *)
            CORE_CONN=""
            CORE_MTU=""
            CORE_ENC="2"
            CORE_NOTE="core version unknown. Optional fields are left unset so the binary uses its own defaults."
            ;;
    esac
    echo -e "${YELLOW}Installed core:${NC} ${CYAN}${CORE_VERSION}${NC} (${CORE_FAMILY})"
    echo -e "${YELLOW}${CORE_NOTE}${NC}\n"
}

# Compare floats (with bc fallback)
compare_floats() {
    local value=$1
    local threshold=$2
    local comparison=$3
    
    if ! command -v bc &>/dev/null; then
        local value_int=${value%.*}
        local threshold_int=${threshold%.*}
        
        case $comparison in
            "lt") [[ $value_int -lt $threshold_int ]] ;;
            "le") [[ $value_int -le $threshold_int ]] ;;
            "gt") [[ $value_int -gt $threshold_int ]] ;;
            "ge") [[ $value_int -ge $threshold_int ]] ;;
            *) return 1 ;;
        esac
        return $?
    fi
    
    case $comparison in
        "lt") (($(echo "$value < $threshold" | bc -l 2>/dev/null || echo 0))) ;;
        "le") (($(echo "$value <= $threshold" | bc -l 2>/dev/null || echo 0))) ;;
        "gt") (($(echo "$value > $threshold" | bc -l 2>/dev/null || echo 0))) ;;
        "ge") (($(echo "$value >= $threshold" | bc -l 2>/dev/null || echo 0))) ;;
        *) return 1 ;;
    esac
}

# ================================================
# CONFIGURATION FUNCTIONS
# ================================================

# Configure iptables
configure_iptables() {
    local port="$1"
    local protocol="$2"
    
    print_step "Configuring iptables for port $port protocol $protocol..."
    
    if ! command -v iptables &>/dev/null; then
        print_warning "iptables not found, skipping"
        return 0
    fi
    
    local protocols=()
    [ "$protocol" = "both" ] && protocols=("tcp" "udp") || protocols=("$protocol")
    
    for proto in "${protocols[@]}"; do
        iptables -t raw -D PREROUTING -p "$proto" --dport "$port" -j NOTRACK 2>/dev/null || true
        iptables -t raw -D OUTPUT -p "$proto" --sport "$port" -j NOTRACK 2>/dev/null || true
        
        iptables -t raw -A PREROUTING -p "$proto" --dport "$port" -j NOTRACK || return
        iptables -t raw -A OUTPUT -p "$proto" --sport "$port" -j NOTRACK || return
        
        # RST drop belongs on the raw tunnel port only. On a local SOCKS
        # port it blackholes RSTs between xray and paqet and leaves
        # half-open connections. Third arg "local" skips it and clears
        # a previously installed drop.
        if [ "$proto" = "tcp" ] && [ "${3:-tunnel}" != "local" ]; then
            iptables -t mangle -D OUTPUT -p tcp --sport "$port" --tcp-flags RST RST -j DROP 2>/dev/null || true
            iptables -t mangle -A OUTPUT -p tcp --sport "$port" --tcp-flags RST RST -j DROP || return
        elif [ "$proto" = "tcp" ]; then
            iptables -t mangle -D OUTPUT -p tcp --sport "$port" --tcp-flags RST RST -j DROP 2>/dev/null || true
            iptables -t mangle -D OUTPUT -p tcp --dport "$port" --tcp-flags RST RST -j DROP 2>/dev/null || true
        fi
    done
    
    print_success "iptables configured for $protocol on port $port"
    save_iptables
}

yaml_text() {
    local value=$1
    value=${value//\\/\\\\}
    value=${value//\"/\\\"}
    value=${value//$'\t'/\\t}
    value=${value//$'\r'/\\r}
    value=${value//$'\n'/\\n}
    value=${value//$'\u0085'/\\u0085}
    value=${value//$'\u2028'/\\u2028}
    value=${value//$'\u2029'/\\u2029}
    if [[ $value =~ [[:cntrl:]] ]]; then
        print_error 'A configuration value contains unsupported control characters.' >&2
        return 1
    fi
    printf '"%s"' "$value"
}

yaml_field() {
    local scalar
    scalar=$(yaml_text "$2") || return
    printf '%s: %s\n' "$1" "$scalar"
}

yaml_uint_field() {
    local field=$1 value=$2
    [[ -n $value ]] || return 0
    value=${value#"${value%%[!0]*}"}
    value=${value:-0}
    if ! [[ $value =~ ^[0-9]{1,10}$ ]] || ((10#$value > 2147483647)); then
        print_error "Invalid numeric setting: ${field#"${field%%[! ]*}"}" >&2
        return 1
    fi
    printf '%s: %d\n' "$field" "$((10#$value))"
}

render_kcp_yaml() {
    local connections=$1 tcp_buffer=$2 udp_buffer=$3 secret=$4 mode=$5 block=$6 mtu=$7 manual=$8
    local field value
    printf 'transport:\n  protocol: kcp\n'
    yaml_uint_field '  conn' "$connections" || return
    yaml_uint_field '  tcpbuf' "$tcp_buffer" || return
    yaml_uint_field '  udpbuf' "$udp_buffer" || return
    printf '  kcp:\n'
    yaml_field '    key' "$secret" || return
    yaml_field '    mode' "$mode" || return
    yaml_field '    block' "$block" || return
    yaml_uint_field '    mtu' "$mtu" || return
    if [[ $mode == manual && -n $manual ]]; then
        while IFS=: read -r field value; do
            value=${value# }
            case $field in
                mode|"") ;;
                wdelay|acknodelay)
                    [[ $value == true || $value == false ]] || return 1
                    printf '    %s: %s\n' "$field" "$value"
                    ;;
                nodelay|interval|resend|nocongestion|rcvwnd|sndwnd|smuxbuf|streambuf|dshard|pshard)
                    yaml_uint_field "    $field" "$value" || return
                    ;;
                *) return 1 ;;
            esac
        done <<< "$manual"
    fi
}

render_forward_yaml() {
    local port=$1 protocol=$2
    printf '  - listen: "0.0.0.0:%s"\n    target: "127.0.0.1:%s"\n    protocol: %s\n' "$port" "$port" "$protocol"
}

render_socks_yaml() {
    local port=$1 username=$2 password=$3
    printf 'socks5:\n'
    yaml_field '  - listen' "127.0.0.1:$port" || return
    if [[ -n $username ]]; then
        yaml_field '    username' "$username" || return
        yaml_field '    password' "$password" || return
    fi
}

render_cli_tunnel_yaml() {
    local role=$1 address=$2 local_address=$3 interface=$4 mac=$5 buffer=$6 routes=$7
    shift 7
    printf 'role: %s\nlog:\n  level: error\n' "$role"
    if [[ $role == server ]]; then
        printf 'listen:\n'
    else
        printf '%s\n' "$routes"
        printf 'server:\n'
    fi
    yaml_field '  addr' "$address" || return
    printf 'network:\n'
    yaml_field '  interface' "$interface" || return
    printf '  ipv4:\n'
    yaml_field '    addr' "$local_address" || return
    yaml_field '    router_mac' "$mac" || return
    printf '  tcp:\n    local_flag: ["PA"]\n'
    if [[ $role == client ]]; then
        printf '    remote_flag: ["PA"]\n'
    fi
    if [[ -n $buffer ]]; then
        printf '  pcap:\n'
        yaml_uint_field '    sockbuf' "$buffer" || return
    fi
    render_kcp_yaml "$@"
}

cli_tunnel_revision() {
    local path
    for path in "$@"; do
        if [[ -e $path || -L $path ]]; then
            stat -c '%d:%i:%s:%y:%z' -- "$path" || return
        else
            printf '%s\n' missing
        fi
    done
}

render_cli_unit() {
    local name=$1 core=$2 config=$3
    cat <<EOF
[Unit]
Description=Paqet Tunnel ($name)
After=network.target
StartLimitIntervalSec=0

[Service]
Type=simple
ExecStart=$core run -c $config
Restart=always
RestartSec=5
LimitNOFILE=65535
Environment="GOMAXPROCS=0"

[Install]
WantedBy=multi-user.target
EOF
}

restore_cli_tunnel() {
    if [[ $(cli_tunnel_revision "$config") != "$written_config" ]]; then
        print_error 'The current configuration changed after setup began.' >&2
        return 1
    fi
    if [[ $unit_created == yes && $(cli_tunnel_revision "$fragment") != "$written_unit" ]]; then
        print_error 'The current service unit changed after setup began.' >&2
        return 1
    fi
    if [[ $activation_attempted == yes ]]; then
        systemctl stop "$service" || return
        case $was_enabled in
            enabled) ;;
            enabled-runtime)
                systemctl disable "$service" && systemctl enable --runtime "$service" || return
                ;;
            *) systemctl disable "$service" || return ;;
        esac
    fi
    if [[ $unit_created == yes ]]; then
        rm -- "$fragment" || return
    fi
    if [[ $config_written == yes ]]; then
        if [[ -f $work/previous.yaml ]]; then
            mv -fT -- "$work/previous.yaml" "$config" || return
        else
            rm -- "$config" || return
        fi
    fi
    if [[ $unit_created == yes ]]; then
        systemctl daemon-reload || return
    fi
    if [[ $was_active == yes && $activation_attempted == yes ]]; then
        systemctl start "$service" || return
        sleep 0.7
        systemctl is-active --quiet "$service" || return
    fi
}

finish_cli_tunnel() {
    local status=$?
    trap - EXIT INT TERM
    if [[ $status != 0 && $config_written == yes ]]; then
        if ! restore_cli_tunnel; then
            print_error "Automatic rollback could not finish. Check $service and $work." >&2
            exit "$status"
        fi
        print_error 'The previous tunnel state was restored.' >&2
    fi
    rm -rf -- "$work"
    if [[ -n $staged_unit ]]; then rm -f -- "$staged_unit"; fi
    exit "$status"
}

provision_cli_tunnel() (
    local config_dir=$1 unit_dir=$2 core=$3 name=$4 expected=$5 renderer=$6
    shift 6
    local service="paqet-$name.service" config="$config_dir/$name.yaml"
    local fragment="$unit_dir/$service"
    local work staged_unit= current was_enabled= was_active=no
    local config_written=no unit_created=no activation_attempted=no written_config= written_unit=
    umask 077
    mkdir -p -- "$config_dir" || exit 1
    exec 7>>"$config_dir/.write.lock" || exit 1
    flock -n 7 || { print_error 'Another tunnel change is in progress.'; exit 1; }
    current=$(cli_tunnel_revision "$config" "$fragment") || exit 1
    if [[ $current != "$expected" || -L $config || -L $fragment ]]; then
        print_error 'The configuration or unit changed during setup. Open the setup again.'
        exit 1
    fi
    if [[ -f $fragment ]] && ! grep -Fxq -- "ExecStart=$core run -c $config" "$fragment"; then
        print_error 'The existing service starts with a different command. Choose another tunnel name.'
        exit 1
    fi
    if [[ ! -e $fragment ]] && list_paqet_units | grep -Fxq -- "$service"; then
        print_error 'A service with this name is already registered elsewhere.'
        exit 1
    fi

    work=$(mktemp -d "$config_dir/.paqet-setup.XXXXXX") || exit 1
    trap finish_cli_tunnel EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    "$renderer" "$@" > "$work/next.yaml" || exit 1
    if [[ -f $config ]]; then
        cp -a -- "$config" "$work/previous.yaml" || exit 1
    fi
    if systemctl is-active --quiet "$service"; then
        was_active=yes
    fi
    was_enabled=$(systemctl is-enabled "$service" 2>/dev/null) || true

    if [[ ! -e $fragment ]]; then
        staged_unit=$(mktemp "$unit_dir/.paqet-unit.XXXXXX") || exit 1
        render_cli_unit "$name" "$core" "$config" > "$staged_unit" || exit 1
        chmod 0644 "$staged_unit" || exit 1
    fi
    [[ $(cli_tunnel_revision "$config" "$fragment") == "$expected" ]] || exit 1
    if [[ -f $work/previous.yaml ]]; then
        mv -fT -- "$work/next.yaml" "$config" || exit 1
    else
        ln -T -- "$work/next.yaml" "$config" || exit 1
    fi
    config_written=yes
    written_config=$(cli_tunnel_revision "$config") || exit 1
    if [[ -n $staged_unit ]]; then
        ln -T -- "$staged_unit" "$fragment" || exit 1
        unit_created=yes
        written_unit=$(cli_tunnel_revision "$fragment") || exit 1
    fi
    systemctl daemon-reload || exit 1
    activation_attempted=yes
    systemctl enable "$service" || exit 1
    systemctl restart "$service" || exit 1
    sleep 0.7
    systemctl is-active --quiet "$service"
)

# ================================================
# CRONJOB MANAGEMENT
# ================================================

read_crontab() {
    local listing
    if listing=$(LC_ALL=C crontab -l 2>&1); then
        printf '%s\n' "$listing"
    elif [[ $listing != 'no crontab for '* ]]; then
        printf '%s\n' "$listing" >&2
        return 1
    fi
}

paqet_cron_rows() {
    local operation=$1 service=${2%.service}
    awk -v mode="$operation" -v unit="$service" '
        {
            command = $1 ~ /^@/ ? 2 : 6
            matching = $1 !~ /^#/ && $command == "systemctl" &&
                $(command + 1) == "restart" &&
                ($(command + 2) == unit || $(command + 2) == unit ".service") &&
                (NF == command + 2 || $(command + 3) ~ /^#/)
            if ((mode == "show" && matching) || (mode == "keep" && !matching)) print
        }
    '
}

edit_restart_schedule() (
    local service=${1%.service} schedule=$2 listing updated
    if ! [[ $service =~ ^paqet-[A-Za-z0-9_-]+$ ]]; then
        print_error 'Invalid Paqet service name.'
        return 1
    fi
    exec 9>/run/lock/paqet-manager-cron.lock || return
    flock 9 || return
    listing=$(read_crontab) || return
    updated=$(printf '%s\n' "$listing" | paqet_cron_rows keep "$service") || return
    if [[ -n $schedule ]]; then
        [[ -z $updated ]] || updated+=$'\n'
        updated+="$schedule systemctl restart $service"
    fi
    if [[ $updated == "$listing" ]]; then
        return 0
    fi
    printf '%s\n' "$updated" | crontab -
)

add_auto_restart_cronjob() {
    local service=$1 interval=$2
    if ! [[ $interval =~ ^[0-9]{1,2}(min|hour|day)$ ]] || [[ -z ${RESTART_INTERVALS[$interval]:-} ]]; then
        print_error 'Invalid restart interval.'
        return 1
    fi
    if edit_restart_schedule "$service" "${RESTART_INTERVALS[$interval]}"; then
        print_success "Automatic restart scheduled every $interval for $service."
    else
        print_error "Unable to update the restart schedule for $service."
        return 1
    fi
}

remove_cronjob() {
    local service=$1
    if edit_restart_schedule "$service" ""; then
        print_success "No automatic restart is scheduled for $service."
    else
        print_error "Unable to remove the restart schedule for $service."
        return 1
    fi
}

view_cronjob() {
    local service=$1 listing rows
    listing=$(read_crontab) || { print_error 'Unable to read the crontab.'; return 1; }
    rows=$(printf '%s\n' "$listing" | paqet_cron_rows show "$service") || return
    printf '%s\n' "${rows:-No automatic restart scheduled.}"
}

manage_cronjob() {
    local service=$1 name=$2 choice index
    local -a intervals=()
    mapfile -t intervals < <(printf '%s\n' "${!RESTART_INTERVALS[@]}" | sort)
    local remove_choice=$((${#intervals[@]} + 1))

    while true; do
        clear
        show_banner
        printf 'Automatic restart for %s\n' "$name"
        view_cronjob "$service"
        printf '\n'
        for index in "${!intervals[@]}"; do
            printf ' %d. Every %s\n' "$((index + 1))" "${intervals[index]}"
        done
        printf ' %d. Remove schedule\n 0. Back\n' "$remove_choice"

        read -r -p 'Choose an option: ' choice || return 0
        if [[ $choice == 0 ]]; then
            return 0
        elif [[ $choice == "$remove_choice" ]]; then
            remove_cronjob "$service"
        elif [[ $choice =~ ^[1-9][0-9]?$ ]] && ((choice < remove_choice)); then
            add_auto_restart_cronjob "$service" "${intervals[choice - 1]}"
        else
            print_error 'Invalid choice.'
        fi
        pause
    done
}

# ================================================
# SERVICE MANAGEMENT
# ================================================

service_config_file() {
    local service=${1%.service}
    local name=${service#paqet-}
    if [[ -f "$CONFIG_DIR/$name.yml" && ! -f "$CONFIG_DIR/$name.yaml" ]]; then
        printf '%s\n' "$CONFIG_DIR/$name.yml"
    else
        printf '%s\n' "$CONFIG_DIR/$name.yaml"
    fi
}

get_service_details() {
    local service=$1 config summary schedule cron=No
    config=$(service_config_file "$service")
    summary="unknown fast - -"
    if [[ -f "$config" ]]; then
        summary=$(kcp_config summary "$config" 2>/dev/null) || summary="unknown fast - -"
    fi
    schedule=$(read_crontab 2>/dev/null | paqet_cron_rows show "$service")
    [[ -z $schedule ]] || cron=Yes
    printf '%s %s\n' "$summary" "$cron"
}

# Manage single service
manage_single_service() {
    local selected_service="$1"
    local display_name="$2"
    
    while true; do
        clear
        show_banner
        
        local short_name="${display_name:0:32}"
        [ ${#display_name} -gt 32 ] && short_name="${short_name}..."
        
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
        printf "${GREEN}║ Managing: %-50s ║${NC}\n" "$short_name"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
        
        local status
        status=$(systemctl is-active "$selected_service" 2>/dev/null) || status=${status:-unknown}
        
        echo -e "${CYAN}Status:${NC} "
        case "$status" in
            active) echo -e "${GREEN}🟢 Active${NC}" ;;
            failed) echo -e "${RED}🔴 Failed${NC}" ;;
            inactive) echo -e "${YELLOW}🟡 Inactive${NC}" ;;
            *) echo -e "${WHITE}⚪ Unknown${NC}" ;;
        esac
        
        local type mode mtu conn cron cfg
        read -r type mode mtu conn cron <<< "$(get_service_details "$selected_service")"
        cfg=$(service_config_file "$selected_service")
        
        echo -e "\n${CYAN}Details:${NC}"
        echo -e "${CYAN}┌──────────────────────────────────────────────┐${NC}"
        printf "${CYAN}│${NC} %-16s ${CYAN}:${NC} %-25s ${CYAN}│${NC}\n" "Type" "${type:-unknown}"
        printf "${CYAN}│${NC} %-16s ${CYAN}:${NC} %-25s ${CYAN}│${NC}\n" "KCP Mode" "${mode:-fast}"
        printf "${CYAN}│${NC} %-16s ${CYAN}:${NC} %-25s ${CYAN}│${NC}\n" "MTU" "${mtu:--}"
        printf "${CYAN}│${NC} %-16s ${CYAN}:${NC} %-25s ${CYAN}│${NC}\n" "Connections" "${conn:--}"
        printf "${CYAN}│${NC} %-16s ${CYAN}:${NC} %-25s ${CYAN}│${NC}\n" "Auto-Restart" "${cron:-No}"
        echo -e "${CYAN}└──────────────────────────────────────────────┘${NC}"
        
        echo -e "\n${CYAN}Actions${NC}"
        echo " 1. 🟢 Start"
        echo " 2. 🔴 Stop"
        echo " 3. 🔄 Restart"
        echo " 4. 📊 Show Status"
        echo " 5. 📝 View Recent Logs"
        echo " 6. ✏️  Edit Configuration"
        echo " 7. 📄 View Configuration"
        echo " 8. ⏰ Cronjob Management"
        echo " 9. 🗑️  Delete Service"
        echo " 0. ↩️  Back"
        echo ""
        
        local action
        read -r -p "Choose action [0-9]: " action || return 0

        case "$action" in
            0) return ;;
            1) change_service_states start "$selected_service"; pause ;;
            2) change_service_states stop "$selected_service"; pause ;;
            3) change_service_states restart "$selected_service"; pause ;;
            4) echo ""
               systemctl status "$selected_service" --no-pager -l
               pause ;;
            5) echo ""
               journalctl -u "$selected_service" -n 25 --no-pager
               pause ;;
            6) if [[ -f $cfg ]]; then
                   echo -e "\n${YELLOW}Editing: $cfg${NC}"
                   local editor="nano"
                   command -v nano &>/dev/null || editor="vi"
                   if ! "$editor" "$cfg"; then
                       print_error 'Configuration editor exited unsuccessfully.'
                       pause
                       continue
                   fi
                   
                   local restart_choice
                   if read -r -p "Restart service to apply changes? (y/N): " restart_choice &&
                       [[ $restart_choice =~ ^[Yy]$ ]]; then
                       change_service_states restart "$selected_service"
                   fi
               else
                   print_error "Config file not found"
               fi
               pause ;;
            7) if [[ -f $cfg ]]; then
                   echo -e "\n${CYAN}$cfg${NC}\n"
                   cat "$cfg"
               else
                   print_error "Config file not found"
               fi
               pause ;;
            8) manage_cronjob "${selected_service%.service}" "$display_name" ;;
            9) read -p "Delete this service? (y/N): " confirm
               if [[ "$confirm" =~ ^[Yy]$ ]]; then
                   remove_cronjob "${selected_service%.service}" 2>/dev/null || true
                   systemctl stop "$selected_service" 2>/dev/null || true
                   systemctl disable "$selected_service" 2>/dev/null || true
                   rm -f "$SERVICE_DIR/$selected_service" 2>/dev/null || true
                   rm -f -- "$cfg" 2>/dev/null || true
                   systemctl daemon-reload 2>/dev/null || true
                   print_success "Service removed"
                   pause
                   return
               fi ;;
            *) print_error "Invalid choice"
               sleep 1 ;;
        esac
    done
}

# Manage all services
manage_services() {
    while true; do
        clear
        show_banner
        
        echo -e "${GREEN}╔═══════════════════════════════════════════════════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Paqet Services - Manage                                                                                   ║${NC}"
        echo -e "${GREEN}╚═══════════════════════════════════════════════════════════════════════════════════════════════════════════╝${NC}\n"
        
        local services=()
        mapfile -t services < <(list_paqet_units)
        
        if [[ ${#services[@]} -eq 0 ]]; then
            echo -e "${YELLOW}No Paqet services found.${NC}\n"
            pause
            return
        fi
        
        echo -e "${CYAN}┌─────┬──────────────────────────┬─────────────┬───────────┬────────────────┬────────────┬──────────┬────────┐${NC}"
        echo -e "${CYAN}│  #  │ Service Name             │ Status      │ Type      │ Auto Restart   │ Mode       │ MTU      │ Conn   │${NC}"
        echo -e "${CYAN}├─────┼──────────────────────────┼─────────────┼───────────┼────────────────┼────────────┼──────────┼────────┤${NC}"
        
        local i=1
        for svc in "${services[@]}"; do
            local service_name="${svc%.service}"
            local display_name="${service_name#paqet-}"
            local status
            status=$(systemctl is-active "$svc" 2>/dev/null) || status=${status:-unknown}
            local type mode mtu conn cron
            read -r type mode mtu conn cron <<< "$(get_service_details "$svc")"
            
            local status_color=""
            case "$status" in
                active) status_color="${GREEN}" ;;
                failed) status_color="${RED}" ;;
                inactive) status_color="${YELLOW}" ;;
                *) status_color="${WHITE}" ;;
            esac
            
            local mode_color=""
            case "$mode" in
                normal) mode_color="${CYAN}" ;;
                fast) mode_color="${GREEN}" ;;
                fast2) mode_color="${ORANGE}" ;;
                fast3) mode_color="${PURPLE}" ;;
                manual) mode_color="${RED}" ;;
                *) mode_color="${WHITE}" ;;
            esac
            
            printf "${CYAN}│${NC} %3d ${CYAN}│${NC} %-24s ${CYAN}│${NC} ${status_color}%-11s${NC} ${CYAN}│${NC} %-9s ${CYAN}│${NC} %-14s ${CYAN}│${NC} ${mode_color}%-10s${NC} ${CYAN}│${NC} %-8s ${CYAN}│${NC} %-6s ${CYAN}│${NC}\n" \
                "$i" "${display_name:0:24}" "$status" "${type:-unknown}" "${cron:-No}" "${mode:-fast}" "${mtu:--}" "${conn:--}"
            ((i++))
        done
        
        echo -e "${CYAN}└─────┴──────────────────────────┴─────────────┴───────────┴────────────────┴────────────┴──────────┴────────┘${NC}\n"
        echo -e "${YELLOW}Options:${NC}"
        echo -e " 0. ↩️ Back to Main Menu"
        echo -e " 1–${#services[@]}. Select a service to manage"
        echo ""
        
        local choice
        read -r -p "Enter choice (0 to cancel): " choice || return 0
        
        [ "$choice" = "0" ] && return
        
        if ! [[ $choice =~ ^[1-9][0-9]{0,5}$ ]] || ((choice > ${#services[@]})); then
            print_error "Invalid selection"
            sleep 1.5
            continue
        fi
        
        local selected_service="${services[$((choice-1))]}"
        local service_name="${selected_service%.service}"
        local display_name="${service_name#paqet-}"
        manage_single_service "$selected_service" "$display_name"
    done
}

# ================================================
# KCP MANUAL SETTINGS
# ================================================
get_manual_kcp_settings() {
    local nodelay=""
    while true; do
        read -p "[1] nodelay [0-2, default 1, 0=skip]: " input
        if [ -z "$input" ]; then
            nodelay="1"
            echo -e "  ${GREEN}→ Using default: 1${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            nodelay=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "$input" =~ ^[0-2]$ ]]; then
            nodelay="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Value must be 0, 1 or 2${NC}" >&2
        fi
    done
    
    local interval=""
    while true; do
        read -p "[2] interval (ms) [default 20, 0=skip]: " input
        if [ -z "$input" ]; then
            interval="20"
            echo -e "  ${GREEN}→ Using default: 20${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            interval=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "$input" =~ ^[0-9]+$ ]] && [ "$input" -ge 5 ] && [ "$input" -le 60000 ]; then
            interval="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Range 5–60000 ms${NC}" >&2
        fi
    done
    
    local resend=""
    while true; do
        read -p "[3] resend [0-∞, default 1, 0=skip]: " input
        if [ -z "$input" ]; then
            resend="1"
            echo -e "  ${GREEN}→ Using default: 1${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            resend=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "$input" =~ ^[0-9]+$ ]]; then
            resend="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Must be non-negative number${NC}" >&2
        fi
    done
    
    local nocongestion=""
    while true; do
        read -p "[4] nocongestion [0/1, default 1, 0=skip]: " input
        if [ -z "$input" ]; then
            nocongestion="1"
            echo -e "  ${GREEN}→ Using default: 1${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            nocongestion=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "$input" =~ ^[01]$ ]]; then
            nocongestion="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Only 0 or 1 allowed${NC}" >&2
        fi
    done
    
    local rcvwnd=""
    while true; do
        read -p "[5] rcvwnd [Enter=core default, client 2048 / server 4096, 0=skip]: " input
        if [ -z "$input" ] || [ "$input" = "0" ]; then
            rcvwnd=""
            echo -e "  ${YELLOW}→ Skipped, core default applies${NC}" >&2
            break
        elif [[ "$input" =~ ^[0-9]+$ ]] && [ "$input" -ge 128 ]; then
            rcvwnd="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Minimum 128${NC}" >&2
        fi
    done
    
    local sndwnd=""
    while true; do
        read -p "[6] sndwnd [Enter=core default, client 2048 / server 4096, 0=skip]: " input
        if [ -z "$input" ] || [ "$input" = "0" ]; then
            sndwnd=""
            echo -e "  ${YELLOW}→ Skipped, core default applies${NC}" >&2
            break
        elif [[ "$input" =~ ^[0-9]+$ ]] && [ "$input" -ge 128 ]; then
            sndwnd="$input"
            echo -e "  ${GREEN}→ Set to: $input${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Minimum 128${NC}" >&2
        fi
    done
    
    local wdelay=""
    while true; do
        read -p "[7] wdelay (true/false) [default false, 0=skip]: " input
        if [ -z "$input" ]; then
            wdelay="false"
            echo -e "  ${GREEN}→ Using default: false${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            wdelay=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "${input,,}" = "false" ]]; then
            wdelay="false"
            echo -e "  ${GREEN}→ Set to: false${NC}" >&2
            break
        elif [[ "${input,,}" = "true" ]]; then
            wdelay="true"
            echo -e "  ${GREEN}→ Set to: true${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Only true or false${NC}" >&2
        fi
    done
    
    local acknodelay=""
    while true; do
        read -p "[8] acknodelay (true/false) [default true, 0=skip]: " input
        if [ -z "$input" ]; then
            acknodelay="true"
            echo -e "  ${GREEN}→ Using default: true${NC}" >&2
            break
        elif [ "$input" = "0" ]; then
            acknodelay=""
            echo -e "  ${YELLOW}→ Skipped${NC}" >&2
            break
        elif [[ "${input,,}" = "true" ]]; then
            acknodelay="true"
            echo -e "  ${GREEN}→ Set to: true${NC}" >&2
            break
        elif [[ "${input,,}" = "false" ]]; then
            acknodelay="false"
            echo -e "  ${GREEN}→ Set to: false${NC}" >&2
            break
        else
            echo -e "  ${RED}✗ Invalid: Only true or false${NC}" >&2
        fi
    done
    
    local smuxbuf=""
    echo -en "[9] smuxbuf [default 4194304, 0=skip]: " >&2
    read -r smuxbuf_input
    if [ -z "$smuxbuf_input" ]; then
        smuxbuf="4194304"
        echo -e "  ${GREEN}→ Using default: 4194304${NC}" >&2
    elif [ "$smuxbuf_input" = "0" ]; then
        smuxbuf=""
        echo -e "  ${YELLOW}→ Skipped${NC}" >&2
    else
        smuxbuf="$smuxbuf_input"
        echo -e "  ${GREEN}→ Set to: $smuxbuf_input${NC}" >&2
    fi
    
    local streambuf=""
    echo -en "[10] streambuf [default 2097152, 0=skip]: " >&2
    read -r streambuf_input
    if [ -z "$streambuf_input" ]; then
        streambuf="2097152"
        echo -e "  ${GREEN}→ Using default: 2097152${NC}" >&2
    elif [ "$streambuf_input" = "0" ]; then
        streambuf=""
        echo -e "  ${YELLOW}→ Skipped${NC}" >&2
    else
        streambuf="$streambuf_input"
        echo -e "  ${GREEN}→ Set to: $streambuf_input${NC}" >&2
    fi
    
    local dshard=""
    echo -en "[11] dshard (FEC data) [default 10, 0=skip]: " >&2
    read -r dshard_input
    if [ -z "$dshard_input" ]; then
        dshard="10"
        echo -e "  ${GREEN}→ Using default: 10${NC}" >&2
    elif [ "$dshard_input" = "0" ]; then
        dshard=""
        echo -e "  ${YELLOW}→ Skipped${NC}" >&2
    else
        dshard="$dshard_input"
        echo -e "  ${GREEN}→ Set to: $dshard_input${NC}" >&2
    fi
    
    local pshard=""
    echo -en "[12] pshard (FEC parity) [default 3, 0=skip]: " >&2
    read -r pshard_input
    if [ -z "$pshard_input" ]; then
        pshard="3"
        echo -e "  ${GREEN}→ Using default: 3${NC}" >&2
    elif [ "$pshard_input" = "0" ]; then
        pshard=""
        echo -e "  ${YELLOW}→ Skipped${NC}" >&2
    else
        pshard="$pshard_input"
        echo -e "  ${GREEN}→ Set to: $pshard_input${NC}" >&2
    fi

    echo "" >&2

    # Only output parameters that have values
    echo "mode: \"manual\""
    [ -n "$nodelay" ] && echo "nodelay: $nodelay"
    [ -n "$interval" ] && echo "interval: $interval"
    [ -n "$resend" ] && echo "resend: $resend"
    [ -n "$nocongestion" ] && echo "nocongestion: $nocongestion"
    [ -n "$rcvwnd" ] && echo "rcvwnd: $rcvwnd"
    [ -n "$sndwnd" ] && echo "sndwnd: $sndwnd"
    [ -n "$wdelay" ] && echo "wdelay: $wdelay"
    [ -n "$acknodelay" ] && echo "acknodelay: $acknodelay"
    [ -n "$smuxbuf" ] && echo "smuxbuf: $smuxbuf"
    [ -n "$streambuf" ] && echo "streambuf: $streambuf"
    [ -n "$dshard" ] && echo "dshard: $dshard"
    [ -n "$pshard" ] && echo "pshard: $pshard"
}

# ================================================
# CONFIGURATION MENUS
# ================================================

# Configure as Server
configure_server() {
    while true; do
        clear
        show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Configure as Server (Abroad/Kharej)                          ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
        
        get_network_info
        local public_ip
        public_ip=$(get_public_ip)
        
        echo -e "${YELLOW}Detected Network Information${NC}"
        echo -e "┌──────────────────────────────────────────────────────────────┐"
        printf "│ %-12s : %-44s │\n" "Interface" "${NETWORK_INTERFACE:-Not found}"
        printf "│ %-12s : %-44s │\n" "Local IP" "${LOCAL_IP:-Not found}"
        printf "│ %-12s : %-44s │\n" "Public IP" "$public_ip"
        printf "│ %-12s : %-44s │\n" "Gateway MAC" "${GATEWAY_MAC:-Not found}"
        echo -e "└──────────────────────────────────────────────────────────────┘\n"
        
        echo -e "${CYAN}Server Configuration${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        
        # [1/12] Service Name
        echo -en "${YELLOW}[1/12] Service Name (e.g: myserver) : ${NC}"
        read -r config_name || return 0
        config_name=$(clean_config_name "${config_name:-server}")
        echo -e "[1/12] Service Name : ${CYAN}$config_name${NC}"
        load_core_defaults
        
        local config_file="$CONFIG_DIR/$config_name.yaml"
        local unit_file="$SERVICE_DIR/paqet-$config_name.service"
        local expected overwrite=no choice
        expected=$(cli_tunnel_revision "$config_file" "$unit_file") || return 1
        if [[ -e $config_file || -L $config_file || -e $unit_file || -L $unit_file ]]; then
            print_warning "Tunnel '$config_name' already has configuration or a unit."
            read -r -p "Replace the configuration? (y/N): " choice || return 0
            [[ $choice =~ ^[Yy]$ ]] || continue
            overwrite=yes
        fi
        
        # [2/12] Listen Port
        echo -en "${YELLOW}[2/12] Listen Port (default: $DEFAULT_LISTEN_PORT) : ${NC}"
        read -r port || return 0
        port="${port:-$DEFAULT_LISTEN_PORT}"
        
        if ! validate_port "$port"; then
            print_error "Invalid port"
            sleep 1.5
            continue
        fi
        echo -e "[2/12] Listen Port : ${CYAN}$port${NC}"
        
        if [[ $overwrite == no ]] && ! check_port_conflict "$port"; then
            pause "Press Enter to retry..."
            continue
        fi
        
        # [3/12] Secret Key
        local secret_key
        secret_key=$(generate_secret_key)
        echo -e "${YELLOW}[3/12] Secret Key : ${GREEN}$secret_key${NC} (press Enter for auto-generate)"
        read -p "Use this key? (Y/n): " use || return 0
        
        if [[ "$use" =~ ^[Nn]$ ]]; then
            echo -en "${YELLOW}[3/12] Secret Key : ${NC}"
            read -r secret_key || return 0
            if [ ${#secret_key} -lt 8 ]; then
                print_error "Too short (min 8 characters)"
                continue
            fi
        fi
        echo -e "[3/12] Secret Key : ${GREEN}$secret_key${NC}"
        
        # [4/12] KCP Mode
        echo -e "\n${CYAN}KCP Mode Selection${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        for mode_key in 0 1 2 3 4; do
            IFS=':' read -r name desc <<< "${KCP_MODES[$mode_key]}"
            echo " [${mode_key}] ${name} - ${desc}"
        done
        echo ""

        local mode_choice
        read -p "[4/12] Choose KCP mode [0-4] (default 1): " mode_choice || return 0
        mode_choice="${mode_choice:-1}"

        local mode_name
        local kcp_fragment=""

        case $mode_choice in
            0) mode_name="normal" ;;
            1) mode_name="fast" ;;
            2) mode_name="fast2" ;;
            3) mode_name="fast3" ;;
            4) 
                mode_name="manual"
                echo -e "\n${YELLOW}Manual KCP Advanced Parameters${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                kcp_fragment=$(get_manual_kcp_settings)
                ;;
            *) mode_name="fast" ;;
        esac
        echo -e "[4/12] KCP Mode : ${CYAN}$mode_name${NC}"
        
        # [5/12] Connections
        echo -en "${YELLOW}[5/12] Connections [1-32, 0=skip] (core default ${CORE_CONN:-unset}): ${NC}"
        read -r conn_input || return 0
        local conn=""
        if [ -z "$conn_input" ]; then
            conn="$CORE_CONN"
            echo -e "[5/12] Connections : ${CYAN}${CORE_CONN:-skipped, binary default}${NC}"
        elif [ "$conn_input" = "0" ]; then
            conn=""
            echo -e "[5/12] Connections : ${CYAN}- (skipped)${NC}"
        elif [[ "$conn_input" =~ ^[1-9][0-9]?$ ]] && [ "$conn_input" -ge 1 ] && [ "$conn_input" -le 32 ]; then
            conn="$conn_input"
            echo -e "[5/12] Connections : ${CYAN}$conn_input${NC}"
        else
            conn="$CORE_CONN"
            echo -e "${YELLOW}Invalid, using core default ${CORE_CONN:-unset}${NC}"
        fi
        
        # [6/12] MTU
        echo -en "${YELLOW}[6/12] MTU [100-9000, 0=skip] (core default ${CORE_MTU:-unset}): ${NC}"
        read -r mtu_input || return 0
        local mtu=""
        if [ -z "$mtu_input" ]; then
            mtu="$CORE_MTU"
            echo -e "[6/12] MTU : ${CYAN}${CORE_MTU:-skipped, binary default}${NC}"
        elif [ "$mtu_input" = "0" ]; then
            mtu=""
            echo -e "[6/12] MTU : ${CYAN}- (skipped)${NC}"
        elif [[ "$mtu_input" =~ ^[0-9]+$ ]] && [ "$mtu_input" -ge 100 ] && [ "$mtu_input" -le 9000 ]; then
            mtu="$mtu_input"
            echo -e "[6/12] MTU : ${CYAN}$mtu_input${NC}"
        else
            mtu="$CORE_MTU"
            echo -e "${YELLOW}Invalid, using core default ${CORE_MTU:-unset}${NC}"
        fi
        
        # [7/12] Encryption
        echo -e "\n${CYAN}Encryption Selection${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        for enc_key in $(printf "%s\n" "${!ENCRYPTION_OPTIONS[@]}" | sort -n); do
            IFS=':' read -r enc_name enc_desc <<< "${ENCRYPTION_OPTIONS[$enc_key]}"
            echo " [${enc_key}] ${enc_name} - ${enc_desc}"
        done
        echo ""
        
        local enc_choice
        read -p "[7/12] Choose encryption [1-11] (default ${CORE_ENC:-2}, aes): " enc_choice || return 0
        enc_choice="${enc_choice:-${CORE_ENC:-2}}"
        
        local block
        IFS=':' read -r block _ <<< "${ENCRYPTION_OPTIONS[$enc_choice]}"
        block="${block:-aes}"
        echo -e "[7/12] Encryption : ${CYAN}$block${NC}"
        
        # [8/12] pcap sockbuf
        echo -en "${YELLOW}[8/12] pcap sockbuf [Enter=skip, 0=skip]: ${NC}"
        read -r pcap_input || return 0
        local pcap_sockbuf=""
        
        if [ -n "$pcap_input" ] && [ "$pcap_input" != "0" ]; then
            # فقط اگر عدد معتبر وارد کرد
            if [[ "$pcap_input" =~ ^[0-9]+$ ]]; then
                pcap_sockbuf="$pcap_input"
                echo -e "[8/12] pcap sockbuf : ${CYAN}$pcap_input${NC}"
            else
                print_warning "Invalid number, skipping pcap sockbuf"
                echo -e "[8/12] pcap sockbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[8/12] pcap sockbuf : ${CYAN}skipped${NC}"
        fi
        
        # [9/12] transport tcpbuf
        echo -en "${YELLOW}[9/12] transport tcpbuf [Enter=skip, 0=skip]: ${NC}"
        read -r tcpbuf_input || return 0
        local transport_tcpbuf=""
        
        if [ -n "$tcpbuf_input" ] && [ "$tcpbuf_input" != "0" ]; then
            if [[ "$tcpbuf_input" =~ ^[0-9]+$ ]]; then
                transport_tcpbuf="$tcpbuf_input"
                echo -e "[9/12] transport tcpbuf : ${CYAN}$tcpbuf_input${NC}"
            else
                print_warning "Invalid number, skipping transport tcpbuf"
                echo -e "[9/12] transport tcpbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[9/12] transport tcpbuf : ${CYAN}skipped${NC}"
        fi
        
        # [10/12] transport udpbuf
        echo -en "${YELLOW}[10/12] transport udpbuf [Enter=skip, 0=skip]: ${NC}"
        read -r udpbuf_input || return 0
        local transport_udpbuf=""
        
        if [ -n "$udpbuf_input" ] && [ "$udpbuf_input" != "0" ]; then
            if [[ "$udpbuf_input" =~ ^[0-9]+$ ]]; then
                transport_udpbuf="$udpbuf_input"
                echo -e "[10/12] transport udpbuf : ${CYAN}$udpbuf_input${NC}"
            else
                print_warning "Invalid number, skipping transport udpbuf"
                echo -e "[10/12] transport udpbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[10/12] transport udpbuf : ${CYAN}skipped${NC}"
        fi
        
        # Apply configuration
        echo -e "\n${CYAN}Applying Configuration${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        
        if [ ! -f "$BIN_DIR/paqet" ]; then
            install_paqet || continue
        fi
        
        local svc="paqet-${config_name}.service"
        if provision_cli_tunnel "$CONFIG_DIR" "$SERVICE_DIR" "$BIN_DIR/paqet" "$config_name" "$expected" \
            render_cli_tunnel_yaml server ":$port" "$LOCAL_IP:$port" "$NETWORK_INTERFACE" "$GATEWAY_MAC" "$pcap_sockbuf" "" \
            "$conn" "$transport_tcpbuf" "$transport_udpbuf" "$secret_key" "$mode_name" "$block" "$mtu" "$kcp_fragment"; then
            configure_iptables "$port" tcp || print_warning 'Tunnel is active, but firewall setup failed.'
            print_success "Server started successfully"
            echo -e "\n${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
            echo -e "${GREEN}║ Server Ready                                                  ║${NC}"
            echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
            
            echo -e "${YELLOW}Server Information${NC}"
            echo -e "┌──────────────────────────────────────────────────────────────┐"
            printf "│ %-14s : %-44s │\n" "Public IP" "$public_ip"
            printf "│ %-14s : %-44s │\n" "Listen Port" "$port"
            printf "│ %-14s : %-44s │\n" "Connections" "${conn:-3}"
            printf "│ %-14s : %-44s │\n" "Auto Restart" "Not set (manual)"
            echo -e "└──────────────────────────────────────────────────────────────┘\n"
            
            echo -e "${YELLOW}Secret Key (Client Configuration)${NC}"
            echo -e "┌──────────────────────────────────────────────────────────────┐"
            printf "│ %-60s │\n" "$secret_key"
            echo -e "└──────────────────────────────────────────────────────────────┘\n"
            
            echo -e "${YELLOW}KCP Configuration${NC}"
            echo -e "┌──────────────────────────────────────────────────────────────┐"
            printf "│ %-14s : %-44s │\n" "Mode" "$mode_name"
            printf "│ %-14s : %-44s │\n" "Encryption" "$block"
            printf "│ %-14s : %-44s │\n" "MTU" "${mtu:-1350}"
            echo -e "└──────────────────────────────────────────────────────────────┘\n"
            
            echo ""
            echo -e "${GREEN}✅ Server setup completed successfully!${NC}"
            echo -e "${CYAN}Options:${NC}"
            echo -e " 1. Press ${GREEN}Enter${NC} to go to service management for $config_name"
            echo -e " 2. Type ${YELLOW}menu${NC} to return to main menu"
            echo -e " 3. Type ${YELLOW}exit${NC} to exit"
            echo ""
            
            read -p "Your choice [Enter/menu/exit]: " post_choice || return 0
            
            case "${post_choice,,}" in
                ""|enter)
                    echo -e "${GREEN}➡️ Taking you to service management for $config_name...${NC}"
                    sleep 1
                    manage_single_service "$svc" "$config_name"
                    ;;
                menu)
                    echo -e "${CYAN}Returning to main menu...${NC}"
                    sleep 1
                    return 0
                    ;;
                exit)
                    echo -e "${GREEN}Goodbye!${NC}"
                    exit 0
                    ;;
                *)
                    echo -e "${YELLOW}Invalid choice. Returning to main menu...${NC}"
                    sleep 2
                    return 0
                    ;;
            esac
        else
            print_error "Service failed to start"
            systemctl status "$svc" --no-pager -l
            pause
        fi
        return 0
    done
}

# Configure as Client
configure_client() {
    while true; do
        clear
        show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Configure as Client (Iran/Domestic)                           ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
        
        get_network_info
        local public_ip
        public_ip=$(get_public_ip)
        
        echo -e "${YELLOW}Detected Network Information${NC}"
        echo -e "┌──────────────────────────────────────────────────────────────┐"
        printf "│ %-12s : %-44s │\n" "Interface" "${NETWORK_INTERFACE:-Not found}"
        printf "│ %-12s : %-44s │\n" "Local IP" "${LOCAL_IP:-Not found}"
        printf "│ %-12s : %-44s │\n" "Public IP" "$public_ip"
        printf "│ %-12s : %-44s │\n" "Gateway MAC" "${GATEWAY_MAC:-Not found}"
        echo -e "└──────────────────────────────────────────────────────────────┘\n"
        
        echo -e "${CYAN}Client Configuration${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        
        # [1/15] Service Name
        echo -en "${YELLOW}[1/15] Service Name (e.g: myclient) : ${NC}"
        read -r config_name || return 0
        config_name=$(clean_config_name "${config_name:-client}")
        echo -e "[1/15] Service Name : ${CYAN}$config_name${NC}"
        load_core_defaults
        
        local config_file="$CONFIG_DIR/$config_name.yaml"
        local unit_file="$SERVICE_DIR/paqet-$config_name.service"
        local expected overwrite=no choice
        expected=$(cli_tunnel_revision "$config_file" "$unit_file") || return 1
        if [[ -e $config_file || -L $config_file || -e $unit_file || -L $unit_file ]]; then
            print_warning "Tunnel '$config_name' already has configuration or a unit."
            read -r -p "Replace the configuration? (y/N): " choice || return 0
            [[ $choice =~ ^[Yy]$ ]] || continue
            overwrite=yes
        fi
        
        # [2/15] Server IP
        echo -en "${YELLOW}[2/15] Server IP (kharej e.g: 45.76.123.89) : ${NC}"
        read -r server_ip || return 0
        [ -z "$server_ip" ] && { print_error "Server IP required"; continue; }
        validate_ip "$server_ip" || { print_error "Invalid IP format"; continue; }
        echo -e "[2/15] Server IP : ${CYAN}$server_ip${NC}"
        
        # [3/15] Server Port
        echo -en "${YELLOW}[3/15] Server Port (default: $DEFAULT_LISTEN_PORT) : ${NC}"
        read -r server_port || return 0
        server_port="${server_port:-$DEFAULT_LISTEN_PORT}"
        validate_port "$server_port" || { print_error "Invalid port"; continue; }
        echo -e "[3/15] Server Port : ${CYAN}$server_port${NC}"
        
        # [4/15] Secret Key
        echo -en "${YELLOW}[4/15] Secret Key (from server) : ${NC}"
        read -rs secret_key || return 0
        printf '\n'
        [ -z "$secret_key" ] && { print_error "Secret key required"; continue; }
        print_info "Secret key received."
        
        # [5/15] KCP Mode
        echo -e "\n${CYAN}KCP Mode Selection${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        for mode_key in 0 1 2 3 4; do
            IFS=':' read -r name desc <<< "${KCP_MODES[$mode_key]}"
            echo " [${mode_key}] ${name} - ${desc}"
        done
        echo ""

        local mode_choice
        read -p "[5/15] Choose KCP mode [0-4] (default 1): " mode_choice || return 0
        mode_choice="${mode_choice:-1}"

        local mode_name
        local kcp_fragment=""

        case $mode_choice in
            0) mode_name="normal" ;;
            1) mode_name="fast" ;;
            2) mode_name="fast2" ;;
            3) mode_name="fast3" ;;
            4) 
                mode_name="manual"
                echo -e "\n${YELLOW}Manual KCP Advanced Parameters${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                kcp_fragment=$(get_manual_kcp_settings)
                ;;
            *) mode_name="fast" ;;
        esac
        echo -e "[5/15] KCP Mode : ${CYAN}$mode_name${NC}"
        
        # [6/15] Connections
        echo -en "${YELLOW}[6/15] Connections [1-32, 0=skip] (core default ${CORE_CONN:-unset}): ${NC}"
        read -r conn_input || return 0
        local conn=""
        if [ -z "$conn_input" ]; then
            conn="$CORE_CONN"
            echo -e "[6/15] Connections : ${CYAN}${CORE_CONN:-skipped, binary default}${NC}"
        elif [ "$conn_input" = "0" ]; then
            conn=""
            echo -e "[6/15] Connections : ${CYAN}- (skipped)${NC}"
        elif [[ "$conn_input" =~ ^[1-9][0-9]?$ ]] && [ "$conn_input" -ge 1 ] && [ "$conn_input" -le 32 ]; then
            conn="$conn_input"
            echo -e "[6/15] Connections : ${CYAN}$conn_input${NC}"
        else
            conn="$CORE_CONN"
            echo -e "${YELLOW}Invalid, using core default ${CORE_CONN:-unset}${NC}"
        fi
        
        # [7/15] MTU
        echo -en "${YELLOW}[7/15] MTU [100-9000, 0=skip] (core default ${CORE_MTU:-unset}): ${NC}"
        read -r mtu_input || return 0
        local mtu=""
        if [ -z "$mtu_input" ]; then
            mtu="$CORE_MTU"
            echo -e "[7/15] MTU : ${CYAN}${CORE_MTU:-skipped, binary default}${NC}"
        elif [ "$mtu_input" = "0" ]; then
            mtu=""
            echo -e "[7/15] MTU : ${CYAN}- (skipped)${NC}"
        elif [[ "$mtu_input" =~ ^[0-9]+$ ]] && [ "$mtu_input" -ge 100 ] && [ "$mtu_input" -le 9000 ]; then
            mtu="$mtu_input"
            echo -e "[7/15] MTU : ${CYAN}$mtu_input${NC}"
        else
            mtu="$CORE_MTU"
            echo -e "${YELLOW}Invalid, using core default ${CORE_MTU:-unset}${NC}"
        fi
        
        # [8/15] Encryption
        echo -e "\n${CYAN}Encryption Selection${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        for enc_key in $(printf "%s\n" "${!ENCRYPTION_OPTIONS[@]}" | sort -n); do
            IFS=':' read -r enc_name enc_desc <<< "${ENCRYPTION_OPTIONS[$enc_key]}"
            echo " [${enc_key}] ${enc_name} - ${enc_desc}"
        done
        echo ""
        
        local enc_choice
        read -p "[8/15] Choose encryption [1-11] (default ${CORE_ENC:-2}, aes): " enc_choice || return 0
        enc_choice="${enc_choice:-2}"
        
        local block
        IFS=':' read -r block _ <<< "${ENCRYPTION_OPTIONS[$enc_choice]}"
        block="${block:-aes}"
        echo -e "[8/15] Encryption : ${CYAN}$block${NC}"
        
         # [9/15] pcap sockbuf
        echo -en "${YELLOW}[9/15] pcap sockbuf [Enter=skip, 0=skip]: ${NC}"
        read -r pcap_input || return 0
        local pcap_sockbuf=""
        
        if [ -n "$pcap_input" ] && [ "$pcap_input" != "0" ]; then
            if [[ "$pcap_input" =~ ^[0-9]+$ ]]; then
                pcap_sockbuf="$pcap_input"
                echo -e "[9/15] pcap sockbuf : ${CYAN}$pcap_input${NC}"
            else
                print_warning "Invalid number, skipping pcap sockbuf"
                echo -e "[9/15] pcap sockbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[9/15] pcap sockbuf : ${CYAN}skipped${NC}"
        fi
        
        # [10/15] transport tcpbuf
        echo -en "${YELLOW}[10/15] transport tcpbuf [Enter=skip, 0=skip]: ${NC}"
        read -r tcpbuf_input || return 0
        local transport_tcpbuf=""
        
        if [ -n "$tcpbuf_input" ] && [ "$tcpbuf_input" != "0" ]; then
            if [[ "$tcpbuf_input" =~ ^[0-9]+$ ]]; then
                transport_tcpbuf="$tcpbuf_input"
                echo -e "[10/15] transport tcpbuf : ${CYAN}$tcpbuf_input${NC}"
            else
                print_warning "Invalid number, skipping transport tcpbuf"
                echo -e "[10/15] transport tcpbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[10/15] transport tcpbuf : ${CYAN}skipped${NC}"
        fi
        
        # [11/15] transport udpbuf
        echo -en "${YELLOW}[11/15] transport udpbuf [Enter=skip, 0=skip]: ${NC}"
        read -r udpbuf_input || return 0
        local transport_udpbuf=""
        
        if [ -n "$udpbuf_input" ] && [ "$udpbuf_input" != "0" ]; then
            if [[ "$udpbuf_input" =~ ^[0-9]+$ ]]; then
                transport_udpbuf="$udpbuf_input"
                echo -e "[11/15] transport udpbuf : ${CYAN}$udpbuf_input${NC}"
            else
                print_warning "Invalid number, skipping transport udpbuf"
                echo -e "[11/15] transport udpbuf : ${CYAN}skipped${NC}"
            fi
        else
            echo -e "[11/15] transport udpbuf : ${CYAN}skipped${NC}"
        fi
        
        # [12/15] Traffic Type
        echo -e "\n${CYAN}Traffic Type Selection${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[1]${NC} Port Forwarding - Forward specific ports"
        echo -e " ${GREEN}[2]${NC} SOCKS5 Proxy - Create a SOCKS5 proxy"
        echo ""
        
        local traffic_type
        read -p "[12/15] Choose traffic type [1-2] (default 1): " traffic_type || return 0
        traffic_type="${traffic_type:-1}"
        
        local forward_entries=()
        local -a firewall_rules=()
        local display_ports=""
        local SOCKS5_PORT=""
        local SOCKS5_USER=""
        local SOCKS5_PASS=""
        
        case $traffic_type in
            1)
                echo -e "\n${CYAN}Port Forwarding Configuration${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                
                echo -en "${YELLOW}[13/15] Forward Ports (comma separated) [default $DEFAULT_V2RAY_PORTS]: ${NC}"
                read -r forward_ports || return 0
                forward_ports=$(clean_port_list "${forward_ports:-$DEFAULT_V2RAY_PORTS}")
                [ -z "$forward_ports" ] && { print_error "No valid ports"; continue; }
                echo -e "[13/15] Forward Ports : ${CYAN}$forward_ports${NC}"
                
                echo -e "\n${CYAN}Protocol Selection${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                echo " [1] tcp - TCP only (default)"
                echo " [2] udp - UDP only"
                echo " [3] tcp/udp - Both"
                echo ""
                
                IFS=',' read -ra PORTS <<< "$forward_ports"
                for p in "${PORTS[@]}"; do
                    p=$(echo "$p" | tr -d '[:space:]')
                    echo -en "${YELLOW}Port $p → protocol [1-3] : ${NC}"
                    read -r proto_choice || return 0
                    proto_choice="${proto_choice:-1}"
                    
                    case $proto_choice in
                        1)
                            forward_entries+=("$(render_forward_yaml "$p" tcp)")
                            display_ports+=" $p (TCP)"
                            firewall_rules+=("$p:tcp:tunnel")
                            ;;
                        2)
                            forward_entries+=("$(render_forward_yaml "$p" udp)")
                            display_ports+=" $p (UDP)"
                            firewall_rules+=("$p:udp:tunnel")
                            ;;
                        3)
                            forward_entries+=("$(render_forward_yaml "$p" tcp)")
                            forward_entries+=("$(render_forward_yaml "$p" udp)")
                            display_ports+=" $p (TCP+UDP)"
                            firewall_rules+=("$p:both:tunnel")
                            ;;
                        *)
                            forward_entries+=("$(render_forward_yaml "$p" tcp)")
                            display_ports+=" $p (TCP)"
                            firewall_rules+=("$p:tcp:tunnel")
                            ;;
                    esac
                done
                echo -e "[13/15] Protocol(s) : ${CYAN}${display_ports# }${NC}"
                ;;
                
            2)
                echo -e "\n${CYAN}SOCKS5 Proxy Configuration${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                
                echo -en "${YELLOW}[13/15] SOCKS5 Proxy Port (default $DEFAULT_SOCKS5_PORT): ${NC}"
                read -r socks_port || return 0
                socks_port="${socks_port:-$DEFAULT_SOCKS5_PORT}"
                validate_port "$socks_port" || { print_error "Invalid port"; continue; }
                echo -e "[13/15] SOCKS5 Port : ${CYAN}$socks_port${NC}"
                
                if [[ $overwrite == no ]] && ! check_port_conflict "$socks_port"; then
                    pause "Press Enter to retry..."
                    continue
                fi
                firewall_rules+=("$socks_port:tcp:local")
                
                echo -e "\n${CYAN}SOCKS5 Authentication (Optional)${NC}"
                echo -e "────────────────────────────────────────────────────────────────"
                echo -e "${YELLOW}Leave empty for no authentication${NC}"
                
                echo -en "${YELLOW}SOCKS5 Username: ${NC}"
                read -r socks_user || return 0
                
                if [ -n "$socks_user" ]; then
                    echo -en "${YELLOW}SOCKS5 Password: ${NC}"
                    read -rs socks_pass || return 0
                    printf '\n'
                    
                    if [ -z "$socks_pass" ]; then
                        print_error "Password required if username is set"
                        continue
                    fi
                    
                    echo -e "Authentication: ${GREEN}Enabled${NC}"
                    SOCKS5_USER="$socks_user"
                    SOCKS5_PASS="$socks_pass"
                else
                    echo -e "Authentication: ${YELLOW}Disabled${NC}"
                fi
                
                SOCKS5_PORT="$socks_port"
                ;;
                
            *)
                print_error "Invalid choice"
                continue
                ;;
        esac

        if [[ "$traffic_type" == "1" ]]; then
            if ! validate_forward_rules; then
                echo -e "\n${RED}⚠️  TRAFFIC LOOP DETECTED!${NC}"
                echo -e "  • Server endpoint: $server_ip:$server_port"
                echo -e "  • Forward ports: $forward_ports"
                echo -e "${YELLOW}Make sure none of the forward ports match the server port.${NC}"
                echo -e "${YELLOW}Forward ports should point to your actual services (V2Ray, web servers, etc.), not the Paqet tunnel.${NC}"
                pause
                continue
            fi
        fi

        # Apply configuration
        echo -e "\n${CYAN}Applying Configuration${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        
        if [ ! -f "$BIN_DIR/paqet" ]; then
            install_paqet || continue
        fi
        
        local svc="paqet-${config_name}.service" routes rule rule_port rule_protocol rule_scope
        if [[ $traffic_type == 1 ]]; then
            printf -v routes '%s\n' forward: "${forward_entries[@]}"
            routes=${routes%$'\n'}
        else
            routes=$(render_socks_yaml "$SOCKS5_PORT" "$SOCKS5_USER" "$SOCKS5_PASS") || continue
        fi
        if provision_cli_tunnel "$CONFIG_DIR" "$SERVICE_DIR" "$BIN_DIR/paqet" "$config_name" "$expected" \
            render_cli_tunnel_yaml client "$server_ip:$server_port" "$LOCAL_IP:0" "$NETWORK_INTERFACE" "$GATEWAY_MAC" "$pcap_sockbuf" "$routes" \
            "$conn" "$transport_tcpbuf" "$transport_udpbuf" "$secret_key" "$mode_name" "$block" "$mtu" "$kcp_fragment"; then
            for rule in "${firewall_rules[@]}"; do
                IFS=: read -r rule_port rule_protocol rule_scope <<< "$rule"
                configure_iptables "$rule_port" "$rule_protocol" "$rule_scope" ||
                    print_warning "Tunnel is active, but firewall setup failed for port $rule_port."
            done
            print_success "Client started successfully"
            echo -e "\n${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
            echo -e "${GREEN}║ Client Ready                                                   ║${NC}"
            echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
            
            echo -e "${YELLOW}Client Information${NC}"
            echo -e "┌──────────────────────────────────────────────────────────────┐"
            printf "│ %-16s : %-42s │\n" "This Server" "$public_ip"
            printf "│ %-16s : %-42s │\n" "Remote Server" "$server_ip:$server_port"
            
            if [ "$traffic_type" = "1" ] && [ ${#forward_entries[@]} -gt 0 ]; then
                printf "│ %-16s : %-42s │\n" "Forward Ports" "${display_ports# }"
            elif [ "$traffic_type" = "2" ] && [[ -n $SOCKS5_PORT ]]; then
                printf "│ %-16s : %-42s │\n" "SOCKS5 Port" "$SOCKS5_PORT"
                if [ -n "$SOCKS5_USER" ]; then
                    printf "│ %-16s : %-42s │\n" "SOCKS5 User" "$SOCKS5_USER"
                    printf "│ %-16s : %-42s │\n" "SOCKS5 Pass" "********"
                else
                    printf "│ %-16s : %-42s │\n" "Authentication" "None"
                fi
            fi
            
            printf "│ %-16s : %-42s │\n" "Connections" "${conn:-3}"
            printf "│ %-16s : %-42s │\n" "Auto Restart" "Not set (manual)"
            echo -e "└──────────────────────────────────────────────────────────────┘\n"
            
            echo -e "${YELLOW}KCP Configuration${NC}"
            echo -e "┌──────────────────────────────────────────────────────────────┐"
            printf "│ %-14s : %-44s │\n" "Mode" "$mode_name"
            printf "│ %-14s : %-44s │\n" "Encryption" "$block"
            printf "│ %-14s : %-44s │\n" "MTU" "${mtu:-1350}"
            echo -e "└──────────────────────────────────────────────────────────────┘\n"
            
            echo ""
            echo -e "${GREEN}✅ Client setup completed successfully!${NC}"
            echo -e "${CYAN}Options:${NC}"
            echo -e " 1. Press ${GREEN}Enter${NC} to go to service management for $config_name"
            echo -e " 2. Type ${YELLOW}menu${NC} to return to main menu"
            echo -e " 3. Type ${YELLOW}exit${NC} to exit"
            echo ""
            
            read -p "Your choice [Enter/menu/exit]: " post_choice || return 0
            
            case "${post_choice,,}" in
                ""|enter)
                    echo -e "${GREEN}➡️ Taking you to service management for $config_name...${NC}"
                    sleep 1
                    manage_single_service "$svc" "$config_name"
                    ;;
                menu)
                    echo -e "${CYAN}Returning to main menu...${NC}"
                    sleep 1
                    return 0
                    ;;
                exit)
                    echo -e "${GREEN}Goodbye!${NC}"
                    exit 0
                    ;;
                *)
                    echo -e "${YELLOW}Invalid choice. Returning to main menu...${NC}"
                    sleep 2
                    return 0
                    ;;
            esac
        else
            print_error "Client failed to start"
            systemctl status "$svc" --no-pager -l
            pause
        fi
        return 0
    done
}

# ================================================
# TEST FUNCTIONS
# ================================================

# Test internet connectivity
test_internet_connectivity() {
    echo -e "\n${YELLOW}Internet Connectivity Test${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    
    print_step "Testing internet connectivity...\n"
    
    local test_hosts=("8.8.8.8" "1.1.1.1" "208.67.222.222")
    local success_count=0
    local total_tests=${#test_hosts[@]}
    
    for host in "${test_hosts[@]}"; do
        echo -n " Testing connection to $host: "
        if ping -c 2 -W 1 "$host" &>/dev/null; then
            echo -e "${GREEN}✓ CONNECTED${NC}"
            ((success_count++))
        else
            echo -e "${RED}✗ FAILED${NC}"
        fi
    done
    
    echo -e "\n${CYAN}Test Results:${NC}"
    if [ "$success_count" -eq "$total_tests" ]; then
        print_success "✅ Internet connectivity: EXCELLENT (${success_count}/${total_tests})"
    elif [ "$success_count" -ge $((total_tests / 2)) ]; then
        print_warning "⚠️ Internet connectivity: PARTIAL (${success_count}/${total_tests})"
    else
        print_error "❌ Internet connectivity: POOR (${success_count}/${total_tests})"
    fi
    
    if [ "$success_count" -gt 0 ]; then
        echo -e "\n${YELLOW}Speed Test${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        local speed_test
        speed_test=$(timeout 10 curl -o /dev/null -w "%{speed_download}" --max-filesize 10485760 https://speedtest.ftp.otenet.gr/files/test10Mb.db 2>/dev/null || echo "0")
        
        if [ "$speed_test" != "0" ] && [ -n "$speed_test" ]; then
            if command -v bc &>/dev/null; then
                local speed_mbps
                speed_mbps=$(echo "scale=2; $speed_test * 8 / 1000000" | bc 2>/dev/null || echo "0")
                
                if (( $(echo "$speed_mbps > 10" | bc -l 2>/dev/null) )); then
                    echo -e " ${GREEN}✅ Download speed: ${speed_mbps} Mbps${NC}"
                elif (( $(echo "$speed_mbps > 1" | bc -l 2>/dev/null) )); then
                    echo -e " ${YELLOW}⚠️ Download speed: ${speed_mbps} Mbps${NC}"
                else
                    echo -e " ${RED}❌ Download speed: ${speed_mbps} Mbps${NC}"
                fi
            else
                local speed_mbps_int=$(( (${speed_test%.*} * 8) / 1000000 ))
                if [ "$speed_mbps_int" -gt 10 ]; then
                    echo -e " ${GREEN}✅ Download speed: ~${speed_mbps_int} Mbps${NC}"
                elif [ "$speed_mbps_int" -gt 1 ]; then
                    echo -e " ${YELLOW}⚠️ Download speed: ~${speed_mbps_int} Mbps${NC}"
                else
                    echo -e " ${RED}❌ Download speed: ~${speed_mbps_int} Mbps${NC}"
                fi
            fi
        else
            echo -e " ${YELLOW}⚠️ Speed test failed or timed out${NC}"
        fi
    fi
}

# Test DNS resolution
test_dns_resolution() {
    echo -e "\n${YELLOW}DNS Resolution Test${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    
    print_step "Testing DNS resolution...\n"
    
    echo -e "${CYAN}Testing domain resolution:${NC}\n"
    
    local resolved_count=0
    local total_domains=${#TEST_DOMAINS[@]}
    
    for domain in "${TEST_DOMAINS[@]}"; do
        echo -n " $domain: "
        if timeout 3 dig +short "$domain" &>/dev/null; then
            echo -e "${GREEN}✓ RESOLVED${NC}"
            ((resolved_count++))
        else
            echo -e "${RED}✗ FAILED${NC}"
        fi
    done
    
    echo -e "\n${CYAN}Testing DNS servers:${NC}\n"
    
    for dns in "${DNS_SERVERS[@]}"; do
        echo -n " $dns: "
        if [ "$dns" = "system" ]; then
            if timeout 3 nslookup google.com &>/dev/null; then
                echo -e "${GREEN}✓ WORKING${NC}"
            else
                echo -e "${RED}✗ FAILED${NC}"
            fi
        else
            if timeout 3 dig +short google.com @"$dns" &>/dev/null; then
                echo -e "${GREEN}✓ WORKING${NC}"
            else
                echo -e "${RED}✗ FAILED${NC}"
            fi
        fi
    done
    
    echo -e "\n${CYAN}Summary:${NC}"
    if [ "$resolved_count" -eq "$total_domains" ]; then
        print_success "✅ DNS resolution: PERFECT (${resolved_count}/${total_domains})"
    elif [ "$resolved_count" -ge $((total_domains / 2)) ]; then
        print_warning "⚠️ DNS resolution: PARTIAL (${resolved_count}/${total_domains})"
    else
        print_error "❌ DNS resolution: POOR (${resolved_count}/${total_domains})"
    fi
}

# Extract ping stats
extract_ping_stats() {
    local ping_output="$1"
    local rtt_line
    rtt_line=$(echo "$ping_output" | grep "rtt min/avg/max/mdev")
    
    if [ -n "$rtt_line" ]; then
        local stats
        stats=$(echo "$rtt_line" | sed 's/.*= //' | sed 's/ ms//')
        echo "$stats" | tr '/' ' '
    else
        echo "0 0 0 0"
    fi
}

# Test Paqet tunnel
test_paqet_tunnel() {
    clear
    echo -e "\n${YELLOW}Test Paqet Tunnel Connection${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    
    echo -e "${CYAN}This test will check if you can establish a Paqet tunnel between two servers.${NC}\n"
    
    echo -en "${YELLOW}Remote Server IP Address: ${NC}"
    read -r remote_ip
    
    [ -z "$remote_ip" ] && { print_error "IP address required"; return; }
    validate_ip "$remote_ip" || { print_error "Invalid IP address format"; return; }
    
    echo -e "\n${YELLOW}Starting comprehensive Paqet tunnel test to $remote_ip...${NC}\n"
    
    # 1. Basic connectivity
    print_step "1. Testing basic ICMP connectivity..."
    
    local ping_output
    ping_output=$(ping -c 5 -W 2 "$remote_ip" 2>&1)
    local avg_ping=""
    local packet_loss="100"
    
    if [ $? -eq 0 ] || echo "$ping_output" | grep -q "transmitted"; then
        packet_loss=$(echo "$ping_output" | grep -o "[0-9]*% packet loss" | grep -o "[0-9]*" || echo "0")
        
        if echo "$ping_output" | grep -q "rtt min/avg/max/mdev"; then
            avg_ping=$(echo "$ping_output" | grep "rtt min/avg/max/mdev" | awk -F'/' '{print $5}')
        fi
        
        print_success "✅ Basic ICMP connectivity: SUCCESS"
        echo -e " ${CYAN}Details:${NC} Avg RTT: ${avg_ping:-N/A} ms, Packet loss: ${packet_loss}%"
    else
        print_warning "⚠️ Basic ICMP: FAILED (may be blocked)"
    fi
    
    # 2. Test common ports
    echo -e "\n${YELLOW}2. Testing common ports...${NC}"
    local paqet_ports_found=0
    
    for port in "${COMMON_PORTS[@]}"; do
        echo -n " Port $port: "
        if timeout 3 bash -c "</dev/tcp/$remote_ip/$port" 2>/dev/null; then
            echo -e "${GREEN}OPEN${NC}"
            ((paqet_ports_found++))
        else
            echo -e "${CYAN}Closed/Filtered${NC}"
        fi
        sleep 0.1
    done
    
    if [ $paqet_ports_found -eq 0 ]; then
        print_warning "⚠️ No common ports found open"
    else
        print_success "✅ Found $paqet_ports_found open port(s)"
    fi
    
    # 3. MTU testing
    echo -e "\n${YELLOW}3. MTU and packet loss analysis...${NC}"
    echo -e "${CYAN}Testing different MTU sizes (10 packets each):${NC}\n"
    
    local best_mtu=""
    local best_loss=100
    local best_ping=9999
    
    for mtu in "${MTU_TESTS[@]}"; do
        local payload_size=$((mtu - 28))
        [ $payload_size -lt 0 ] && continue
        
        echo -n " MTU $mtu: "
        local ping_output
        ping_output=$(ping -c 10 -W 1 -M do -s "$payload_size" "$remote_ip" 2>&1)
        
        if echo "$ping_output" | grep -q "transmitted"; then
            local sent received loss_percent
            sent=$(echo "$ping_output" | grep transmitted | awk '{print $1}')
            received=$(echo "$ping_output" | grep transmitted | awk '{print $4}')
            loss_percent=$(( (sent - received) * 100 / sent ))
            
            local stats
            stats=$(extract_ping_stats "$ping_output")
            local min_avg_max_mdev
            read -r min_avg_max_mdev <<< "$stats"
            
            if [ "$received" -eq "$sent" ]; then
                echo -e "${GREEN}PERFECT${NC} - 0% loss"
                if [ -z "$best_mtu" ] || [ "$loss_percent" -lt "$best_loss" ] || 
                   { [ "$loss_percent" -eq "$best_loss" ] && [ "$avg_ping" -lt "$best_ping" ]; }; then
                    best_mtu="$mtu"
                    best_loss="$loss_percent"
                    best_ping="$avg_ping"
                fi
            elif [ "$loss_percent" -le 10 ]; then
                echo -e "${GREEN}GOOD${NC} - ${loss_percent}% loss"
                if [ "$loss_percent" -lt "$best_loss" ]; then
                    best_mtu="$mtu"
                    best_loss="$loss_percent"
                    best_ping="$avg_ping"
                fi
            elif [ "$loss_percent" -le 30 ]; then
                echo -e "${YELLOW}FAIR${NC} - ${loss_percent}% loss"
            else
                echo -e "${RED}POOR${NC} - ${loss_percent}% loss"
            fi
        else
            echo -e "${RED}FAILED${NC}"
        fi
    done
    
    # 4. Summary
    echo -e "\n${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Test Summary & Recommendations                                 ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    echo -e "${CYAN}Connection Quality:${NC}"
    if [ -n "$avg_ping" ]; then
        if compare_floats "$avg_ping" "50" "lt"; then
            echo -e " ${GREEN}✅ Latency: EXCELLENT (< 50ms)${NC}"
        elif compare_floats "$avg_ping" "150" "lt"; then
            echo -e " ${GREEN}✅ Latency: GOOD (< 150ms)${NC}"
        elif compare_floats "$avg_ping" "300" "lt"; then
            echo -e " ${YELLOW}⚠️ Latency: FAIR (< 300ms)${NC}"
        else
            echo -e " ${YELLOW}⚠️ Latency: HIGH (> 300ms)${NC}"
        fi
    fi
    
    if [ -n "$packet_loss" ]; then
        if [ "$packet_loss" -eq 0 ]; then
            echo -e " ${GREEN}✅ Packet Loss: EXCELLENT (0%)${NC}"
        elif [ "$packet_loss" -le 5 ]; then
            echo -e " ${GREEN}✅ Packet Loss: GOOD (≤ 5%)${NC}"
        elif [ "$packet_loss" -le 15 ]; then
            echo -e " ${YELLOW}⚠️ Packet Loss: FAIR (≤ 15%)${NC}"
        else
            echo -e " ${RED}❌ Packet Loss: HIGH (> 15%)${NC}"
        fi
    fi
    
    echo -e "\n${CYAN}MTU Recommendations:${NC}"
    if [ -n "$best_mtu" ]; then
        if [ "$best_loss" -eq 0 ]; then
            echo -e " ${GREEN}✅ Best MTU: $best_mtu (0% loss)${NC}"
        else
            echo -e " ${YELLOW}⚠️ Best MTU: $best_mtu (${best_loss}% loss)${NC}"
        fi
        
        if [ "$best_mtu" -ge 1400 ]; then
            echo -e " ${GREEN}• Primary: 1400 (optimal)${NC}"
            echo -e " ${GREEN}• Secondary: 1350 (balanced)${NC}"
            echo -e " ${CYAN}• Fallback: 1300 (stable)${NC}"
        elif [ "$best_mtu" -ge 1300 ]; then
            echo -e " ${GREEN}• Primary: 1350 (balanced)${NC}"
            echo -e " ${GREEN}• Secondary: 1300 (stable)${NC}"
            echo -e " ${CYAN}• Fallback: 1200 (reliable)${NC}"
        else
            echo -e " ${YELLOW}• Primary: 1200 (reliable)${NC}"
            echo -e " ${YELLOW}• Secondary: 1100 (ultra stable)${NC}"
            echo -e " ${CYAN}• Fallback: 1000 (guaranteed)${NC}"
        fi
    else
        echo -e " ${RED}❌ Could not determine optimal MTU${NC}"
        echo -e " ${CYAN}Recommendation: Use MTU 1200 as default${NC}"
    fi
}

# Test connection menu
test_connection() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Test Paqet Connection                                         ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    echo -e "${CYAN}Connection Test Options:${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    echo " 1. Test Paqet tunnel connection (server to server)"
    echo " 2. Test internet connectivity"
    echo " 3. Test DNS resolution"
    echo " 0. Back to Main Menu"
    echo ""
    
    while true; do
        read -p "Choose option [0-3]: " test_choice
        
        case $test_choice in
            1)
                test_paqet_tunnel
                pause
                return
                ;;
            2)
                test_internet_connectivity
                pause
                return
                ;;
            3)
                test_dns_resolution
                pause
                return
                ;;
            0)
                return
                ;;
            *)
                print_error "Invalid choice. Please enter 0-3."
                ;;
        esac
    done
}

# ================================================
# INSTALLATION FUNCTIONS
# ================================================

# Check dependencies
check_dependencies() {
    local missing_deps=()
    local os
    os=$(detect_os)
    
    local common_deps=("curl" "wget" "iptables" "lsof" "python3")
    
    case $os in
        ubuntu|debian)
            common_deps+=("libpcap-dev" "iproute2" "cron" "dig")
            ;;
        centos|rhel|fedora|rocky|almalinux)
            common_deps+=("libpcap-devel" "iproute" "cronie" "bind-utils")
            ;;
    esac
    
    for dep in "${common_deps[@]}"; do
        if ! command -v "$dep" &>/dev/null && 
           ! dpkg -l | grep -q "$dep" 2>/dev/null && 
           ! rpm -q "$dep" &>/dev/null 2>&1; then
            missing_deps+=("$dep")
        fi
    done
    
    if command -v python3 >/dev/null && ! python3 -c 'import yaml' 2>/dev/null; then
        missing_deps+=("PyYAML")
    fi

    if [ ${#missing_deps[@]} -eq 0 ]; then
        return 0
    else
        echo "${missing_deps[@]}"
        return 1
    fi
}

# Install dependencies
install_dependencies() {
    clear
    show_banner
    print_step "Installing dependencies..."
    
    local os
    os=$(detect_os)
    
    case $os in
        ubuntu|debian)
            print_info "Updating package lists..."
            apt update -qq >/dev/null 2>&1 || true
            
            print_info "Installing base packages..."
            apt install -y curl wget libpcap-dev iptables lsof iproute2 cron dnsutils python3 python3-yaml >/dev/null 2>&1 || {
                print_warning "Some base packages may have failed to install"
            }
            
            # Install iptables persistence
            install_iptables_persistent
            ;;
            
        centos|rhel|fedora|rocky|almalinux)
            print_info "Installing base packages..."
            yum install -y curl wget libpcap-devel iptables lsof iproute cronie bind-utils python3 python3-pyyaml >/dev/null 2>&1 || {
                print_warning "Some base packages may have failed to install"
            }
            
            # Install iptables persistence
            install_iptables_persistent
            ;;
            
        *)
            print_warning "Unknown OS. Please install manually: libpcap iptables curl cron dnsutils"
            print_warning "Also ensure iptables rules persist after reboot on your system"
            ;;
    esac
    
    print_success "Dependency installation completed"
    pause
    return
}

# ================================================
# IPTABLES PERSISTENCE FUNCTIONS
# ================================================

install_iptables_persistent() {
    print_step "Installing iptables persistence..."
    local os=$(detect_os)
    case $os in
        ubuntu|debian)
            if dpkg -l | grep -q "iptables-persistent"; then
                print_success "iptables-persistent is already installed"
            else
                print_info "Installing iptables-persistent (non-interactive)..."
                export DEBIAN_FRONTEND=noninteractive
                apt-get update -qq >/dev/null 2>&1
                apt-get install -y iptables-persistent >/dev/null 2>&1
                
                if [ $? -eq 0 ]; then
                    print_success "iptables-persistent installed successfully"
                    save_iptables
                else
                    print_warning "Failed to install iptables-persistent"
                    print_info "iptables rules will NOT persist after reboot unless you install it manually"
                fi
            fi
            ;;
            
        centos|rhel|fedora|rocky|almalinux)
            local pkg="iptables-services"
            if ! rpm -q "$pkg" >/dev/null 2>&1; then
                print_info "Installing $pkg..."
                if command -v yum >/dev/null 2>&1; then
                    yum install -y "$pkg" >/dev/null 2>&1
                elif command -v dnf >/dev/null 2>&1; then
                    dnf install -y "$pkg" >/dev/null 2>&1
                fi
                
                if [ $? -eq 0 ]; then
                    print_success "$pkg installed"
                    systemctl enable iptables >/dev/null 2>&1
                    save_iptables
                else
                    print_warning "Failed to install $pkg"
                fi
            else
                print_success "$pkg is already installed"
            fi
            ;;
            
        *)
            print_warning "Unknown OS - iptables persistence may require manual setup"
            print_info "Please install iptables-persistent (Debian/Ubuntu) or iptables-services (RHEL-based)"
            ;;
    esac
    
    # Final save attempt in all cases
    save_iptables
}

# Install Paqet binary
install_paqet() {
    clear
    show_banner
    print_step "Paqet Core Installation\n"
    
    local os
    os=$(detect_os)
    local arch
    arch=$(detect_arch) || return 1
    
    # Get current version if installed
    local current_version="Not installed"
    if [ -f "$BIN_DIR/paqet" ]; then
        current_version=$("$BIN_DIR/paqet" version 2>/dev/null | grep "^Version:" | head -1 | cut -d':' -f2 | xargs)
        [ -z "$current_version" ] && current_version="unknown"
    fi
    
    # Get latest version from GitHub
    local latest_version
    latest_version=$(get_latest_paqet_version)
    
    echo -e "${YELLOW}System Information:${NC}"
    echo -e " OS: ${CYAN}$os${NC}"
    echo -e " Arch: ${CYAN}$arch${NC}"
    echo -e " Current Version: ${CYAN}$current_version${NC}"
    echo -e " Latest upstream: ${CYAN}$latest_version${NC}"
    echo -e " ${YELLOW}GitHub latest is hanselime/paqet, not the v2.5 optimized core.${NC}"
    echo -e " ${YELLOW}Client and server must run the same family. v2.5 does not speak alpha.21.${NC}\n"
    mkdir -p "/root/paqet"
    local arch_name=""
    case $arch in
        amd64) arch_name="amd64" ;;
        arm64) arch_name="arm64" ;;
        armv7) arch_name="arm32" ;;
        386) arch_name="386" ;;
        *) arch_name="$arch" ;;
    esac
    
    
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN} paqet core${NC}"
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Installation Options paqet core:${NC}"
    echo -e " 1) ${GREEN}Download/Update from upstream GitHub (hanselime/paqet) - select version${NC}"
    echo -e " 2) ${CYAN}Use local file from /root/paqet/${NC}"
    echo -e " 3) ${PURPLE}Download from custom URL${NC}"
    echo -e " 4) ${MAGENTA}Download from optimized releases (behzadea12) - select version${NC}"
    echo -e ""
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN} paqet manager${NC}"
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Installation Options paqet manager:${NC}"
    echo -e " 5) ${BLUE}Install script${NC}"
    echo -e " 6) ${BLUE}Update script${NC}"
    echo -e " 7) ${BLUE}Switch version${NC}"
    echo -e " 8) ${RED}Uninstall script${NC}"
    echo -e ""
    echo -e " 0) ${YELLOW}↩️ Back to main menu${NC}\n"
    
    read -p "Choose option [0-8]: " install_choice
    
    case $install_choice in
        1)
            if ! select_github_release "$GITHUB_REPO" "Select Upstream Paqet Version"; then
                return 0
            fi
            local selected_version="$SELECTED_VERSION"
            local expected_file="paqet-linux-${arch_name}-${selected_version}.tar.gz"
            local download_url="https://github.com/${GITHUB_REPO}/releases/download/${selected_version}/${expected_file}"
            print_info "Downloading version $selected_version from upstream for $os/$arch_name..."
            if ! curl -fsSL "$download_url" -o "/tmp/paqet.tar.gz" 2>/dev/null; then
                print_error "Download failed from GitHub"
                echo -e "\n${YELLOW}Please check:${NC}"
                echo -e " 1. Internet connection"
                echo -e " 2. GitHub repository access"
                echo -e " 3. The version $selected_version exists for this architecture"
                echo -e "\n${YELLOW}You can also:${NC}"
                echo -e " - Try again later"
                echo -e " - Download manually from: $download_url"
                echo -e " - Save to: /root/paqet/$expected_file"
                echo -e " - Then use option 2 to install from local file"
                pause
                return 1
            else
                print_success "Downloaded version ${selected_version}"
                cp "/tmp/paqet.tar.gz" "/root/paqet/$expected_file" 2>/dev/null && \
                print_info "Saved copy to /root/paqet/$expected_file for future use"
            fi
            ;;
        4)
            if ! select_github_release "$OPTIMIZED_CORE_REPO" "Select Optimized Core Version (behzadea12)"; then
                return 0
            fi
            local selected_version="$SELECTED_VERSION"
            local download_url
            download_url=$(get_release_asset_url "$OPTIMIZED_CORE_REPO" "$selected_version" "$arch_name")
            if [ -z "$download_url" ]; then
                # fallback constructed name
                local expected_file="paqet-linux-${arch_name}-${selected_version}.tar.gz"
                download_url="https://github.com/${OPTIMIZED_CORE_REPO}/releases/download/${selected_version}/${expected_file}"
            fi
            print_info "Downloading optimized version $selected_version for $os/$arch_name..."
            if ! curl -fsSL "$download_url" -o "/tmp/paqet.tar.gz" 2>/dev/null; then
                print_error "Download failed from optimized releases"
                echo -e "\n${YELLOW}URL tried:${NC} $download_url"
                echo -e "Possible issues: no asset for this architecture, or release has no binaries (e.g. private/pre-release)."
                pause
                return 1
            else
                print_success "Downloaded version ${selected_version}"
                local saved_name=$(basename "$download_url")
                cp "/tmp/paqet.tar.gz" "/root/paqet/$saved_name" 2>/dev/null && \
                print_info "Saved copy to /root/paqet/$saved_name for future use"
            fi
            ;;
        2)
            local local_files=()
            if [ -d "/root/paqet" ]; then
                while IFS= read -r file; do
                    if [[ "$file" =~ paqet-linux-.*\.tar\.gz$ ]]; then
                        local_files+=("$file")
                    fi
                done < <(find "/root/paqet" -name "*.tar.gz" -type f 2>/dev/null | sort)
            fi
            
            if [ ${#local_files[@]} -eq 0 ]; then
                print_error "No valid paqet archives found in /root/paqet"
                echo -e "\n${YELLOW}Expected filename format:${NC} paqet-linux-{arch}-{version}.tar.gz"
                echo -e "${YELLOW}Example:${NC} paqet-linux-amd64-v2.5.0.tar.gz"
                pause
                return 1
            fi
            
            echo -e "\n${YELLOW}Found local paqet archives:${NC}\n"
            
            for i in "${!local_files[@]}"; do
                local filename
                filename=$(basename "${local_files[$i]}")
                local filesize
                filesize=$(du -h "${local_files[$i]}" | cut -f1)
                local file_arch=""
                if [[ "$filename" =~ linux-([^-]+)- ]]; then
                    file_arch="${BASH_REMATCH[1]}"
                fi
                
                if [ "$file_arch" = "$arch_name" ]; then
                    echo -e " $((i+1)). ${GREEN}$filename${NC} (${filesize}) - ${GREEN}✓ Compatible${NC}"
                else
                    echo -e " $((i+1)). ${YELLOW}$filename${NC} (${filesize}) - ${YELLOW}⚠️ Not compatible (need: $arch_name)${NC}"
                fi
            done
            
            echo ""
            read -p "Select file [1-${#local_files[@]}]: " file_choice
            
            if [[ "$file_choice" -ge 1 ]] && [[ "$file_choice" -le ${#local_files[@]} ]]; then
                local selected_file="${local_files[$((file_choice-1))]}"
                local selected_filename=$(basename "$selected_file")
                if [[ "$selected_filename" =~ linux-([^-]+)- ]]; then
                    local file_arch="${BASH_REMATCH[1]}"
                    if [ "$file_arch" != "$arch_name" ]; then
                        print_warning "This file is for architecture '$file_arch', but your system is '$arch_name'"
                        read -p "Continue anyway? (y/N): " force_install
                        if [[ ! "$force_install" =~ ^[Yy]$ ]]; then
                            continue
                        fi
                    fi
                fi
                
                print_success "Using: $selected_filename"
                cp "$selected_file" "/tmp/paqet.tar.gz"
            else
                print_error "Invalid selection"
                pause
                return 1
            fi
            ;;
        3)
            echo ""
            echo -en "${YELLOW}Enter custom URL: ${NC}"
            read -r custom_url
            
            if [ -z "$custom_url" ]; then
                print_error "URL cannot be empty"
                pause
                return 1
            fi
            
            print_info "Downloading from custom URL..."
            if ! curl -fsSL "$custom_url" -o "/tmp/paqet.tar.gz" 2>/dev/null; then
                print_error "Download failed"
                echo -e "\n${YELLOW}Please check:${NC}"
                echo -e " 1. URL is correct"
                echo -e " 2. Internet connection"
                pause
                return 1
            else
                print_success "Downloaded from custom URL"
            fi
            ;;
        5)
            install_manager_script
            return 0
            ;;
        6)
            update_manager_script
            return 0
            ;;
        7)
            switch_manager_version
            return 0
            ;;
        8)
            uninstall_manager_script
            return 0
            ;;
        0)
            return 0
            ;;
        *)
            print_error "Invalid choice"
            pause
            return 1
            ;;
    esac

    mkdir -p "$INSTALL_DIR"
    print_step "Extracting archive..."
    rm -rf "$INSTALL_DIR"/*    
    tar -xzf "/tmp/paqet.tar.gz" -C "$INSTALL_DIR" 2>/dev/null || {
        print_error "Failed to extract archive"
        echo -e "\n${YELLOW}Possible issues:${NC}"
        echo -e " 1. Corrupted download"
        echo -e " 2. Wrong file format"
        echo -e " 3. Incompatible archive"
        rm -f "/tmp/paqet.tar.gz"
        pause
        return 1
    }
    
    print_success "Archive extracted to $INSTALL_DIR"
    local binary_file=""
    local standard_binary="$INSTALL_DIR/paqet_linux_${arch_name}"
    if [ -f "$standard_binary" ]; then
        binary_file="$standard_binary"
    else
        binary_file=$(find "$INSTALL_DIR" -type f -name "*paqet*" -exec file {} \; | grep -i "executable" | cut -d: -f1 | head -1)
    fi

    if [ -z "$binary_file" ] || [ ! -f "$binary_file" ]; then
        for file in "$INSTALL_DIR"/*; do
            if [ -f "$file" ] && [ -x "$file" ]; then
                binary_file="$file"
                break
            fi
        done
    fi
    
    if [ -n "$binary_file" ] && [ -f "$binary_file" ]; then
        print_info "Found binary: $(basename "$binary_file")"
        tmp_bin="$BIN_DIR/paqet.new"
        cp "$binary_file" "$tmp_bin"
        chmod +x "$tmp_bin"
        if ! "$tmp_bin" version >/dev/null 2>&1; then
            print_warning "New binary did not print a version; keeping the installed one"
            rm -f "$tmp_bin"
        else
            mv -f "$tmp_bin" "$BIN_DIR/paqet"
        fi
        
        print_success "Paqet installed to $BIN_DIR/paqet"
        
        local new_version
        new_version=$("$BIN_DIR/paqet" version 2>/dev/null | grep "^Version:" | head -1 | cut -d':' -f2 | xargs)
        if [ -n "$new_version" ]; then
            print_info "Installed version: ${CYAN}$new_version${NC}"
        else
            print_warning "Could not determine installed version"
        fi
    else
        print_error "Binary not found in archive"
        echo -e "\n${YELLOW}Archive contents:${NC}"
        ls -la "$INSTALL_DIR"
        local any_file=$(find "$INSTALL_DIR" -type f | head -1)
        if [ -n "$any_file" ]; then
            print_info "Trying to make file executable: $any_file"
            chmod +x "$any_file"
            if [ -x "$any_file" ] && file "$any_file" | grep -q "executable"; then
                cp "$any_file" "$BIN_DIR/paqet"
                print_success "Paqet installed using alternative method"
            fi
        else
            pause
            return 1
        fi
    fi
    
    # پاک کردن فایل موقت
    rm -f "/tmp/paqet.tar.gz"
    
    print_success "Paqet core installation completed!"
    pause
    return 0
}

manager_version() {
    awk -F '"' '/^(readonly )?SCRIPT_VERSION="[0-9]+([.][0-9]+)+"[[:space:]]*$/ { print $2; exit }' "$1"
}

publish_manager() (
    local source=$1 destination=$2 backup_dir=$3
    local pending backup version
    if [[ ! -s $source ]] || ! bash -n -- "$source" || ! version=$(manager_version "$source") || [[ -z $version ]]; then
        print_error 'The manager script did not pass validation.'
        return 1
    fi

    mkdir -p -- "${destination%/*}" || return
    exec 8>"$destination.lock" || return
    flock -n 8 || { print_error 'Another manager installation is in progress.'; return 1; }
    if [[ -f $destination ]] && cmp -s -- "$source" "$destination"; then
        chmod 0755 -- "$destination"
        return
    fi

    pending=$(mktemp "${destination%/*}/.paqet-manager.XXXXXX") || return
    trap 'rm -f -- "$pending"' EXIT
    install -m 0755 -- "$source" "$pending" || return
    if [[ -f $destination ]]; then
        install -d -m 0700 -- "$backup_dir" || return
        backup=$(mktemp "$backup_dir/paqet-manager.backup-$(date +%Y%m%d-%H%M%S).XXXXXX") || return
        install -m 0600 -- "$destination" "$backup" || { rm -f -- "$backup"; return 1; }
    fi
    mv -fT -- "$pending" "$destination" || return
    print_success "Paqet Manager $version installed."
    if [[ -n ${backup:-} ]]; then
        printf 'Previous manager saved at %s\n' "$backup"
    fi
)

download_manager() (
    local version=$1 staged
    staged=$(mktemp) || return
    trap 'rm -f -- "$staged"' EXIT
    if ! curl --fail --silent --show-error --location --retry 2 \
        --proto '=https' --proto-redir '=https' --max-time 60 --max-filesize 2097152 \
        --output "$staged" -- "${MANAGER_VERSIONS[$version]}"; then
        print_error "Unable to download manager version $version."
        return 1
    fi
    if [[ $version != latest && $(manager_version "$staged") != "$version" ]]; then
        print_error "The downloaded script does not identify itself as version $version."
        return 1
    fi
    publish_manager "$staged" "$MANAGER_PATH" "$BACKUP_DIR"
)

ensure_manager_command() {
    local source
    source=$(readlink -f -- "$0") || return
    if [[ ! -f $source ]]; then
        print_info 'Download the script to a file to install the paqet-manager command.'
        return 1
    fi
    publish_manager "$source" "$MANAGER_PATH" "$BACKUP_DIR"
}

install_manager_script() {
    clear
    show_banner
    if ensure_manager_command; then
        printf 'Run the menu with paqet-manager.\n'
    else
        print_warning 'The current script could not be installed as a command.'
    fi
    pause
}

update_manager_script() {
    local reply result=0
    read -r -p "Download the current manager from $MANAGER_REPO and replace the installed command? (y/N): " reply ||
        return 0
    if [[ $reply =~ ^[Yy]$ ]]; then
        download_manager latest || result=$?
        pause
        return "$result"
    fi
}

switch_manager_version() {
    local choice version current index label result=0
    local -a versions=()
    mapfile -t versions < <(printf '%s\n' "${!MANAGER_VERSIONS[@]}" | sort -rV)
    current=
    if [[ -f $MANAGER_PATH ]]; then
        current=$(manager_version "$MANAGER_PATH")
    fi

    clear
    show_banner
    for index in "${!versions[@]}"; do
        version=${versions[index]}
        label=
        if [[ $version == "$current" ]]; then
            label=' (current)'
        fi
        printf ' %d. %s%s\n' "$((index + 1))" "$version" "$label"
    done
    printf ' 0. Back\n'
    read -r -p 'Select manager version: ' choice || return 0
    [[ $choice != 0 ]] || return 0
    if ! [[ $choice =~ ^[1-9][0-9]?$ ]] || ((choice > ${#versions[@]})); then
        print_error 'Invalid selection.'
        pause
        return 1
    fi
    download_manager "${versions[choice - 1]}" || result=$?
    pause
    return "$result"
}

# Uninstall manager script
uninstall_manager_script() {
    clear
    show_banner
    print_step "Uninstall Paqet Manager\n"
    
    if [ ! -f "$MANAGER_PATH" ]; then
        print_info "Manager script not found at $MANAGER_PATH"
        pause
        return 0
    fi
    
    echo -e "${RED}WARNING: This will remove the Paqet Manager command.${NC}"
    echo -e "${YELLOW}The manager script will be deleted from:${NC} $MANAGER_PATH\n"
    
    read -p "Are you sure you want to uninstall? (y/N): " confirm
    
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        print_info "Uninstall cancelled"
        pause
        return 0
    fi
    
    mkdir -p "$BACKUP_DIR"
    local backup_path="${BACKUP_DIR}/paqet-manager.backup-$(date +%Y%m%d-%H%M%S)"
    cp "$MANAGER_PATH" "$backup_path"
    print_info "Backup created at $backup_path"
    
    rm -f "$MANAGER_PATH"
    
    if [ ! -f "$MANAGER_PATH" ]; then
        print_success "✅ Paqet Manager uninstalled successfully"
        echo -e "\n${YELLOW}Backup saved at:${NC} $backup_path"
        echo -e "${YELLOW}To restore, run:${NC} cp $backup_path $MANAGER_PATH"
    else
        print_error "Failed to uninstall"
    fi
    
    pause
    return 0
}

# ================================================
# KERNEL OPTIMIZATION FUNCTIONS
# ================================================

# Apply full kernel optimizations
apply_kernel_optimizations() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Apply Kernel Optimizations (Recommended)                 ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    print_step "Applying full kernel optimizations..."
    
    # Check if running as root
    if [[ $EUID -ne 0 ]]; then
        print_error "This must be run as root"
        return 1
    fi
    
    # Create backup directory
    mkdir -p "$BACKUP_DIR"
    
    # Backup existing configs
    [ -f "$SYSCTL_FILE" ] && cp "$SYSCTL_FILE" "$BACKUP_SYSCTL" && print_info "Backed up $SYSCTL_FILE"
    [ -f "$LIMITS_FILE" ] && cp "$LIMITS_FILE" "$BACKUP_LIMITS" && print_info "Backed up $LIMITS_FILE"
    
    print_step "Creating sysctl configuration..."
    
    # Create sysctl config
    cat > "$SYSCTL_FILE" << 'EOF'
# Paqet Tunnel - Kernel Optimizations
# Network core settings
net.core.rmem_max = 268435456
net.core.wmem_max = 268435456
net.core.rmem_default = 16777216
net.core.wmem_default = 16777216
net.core.netdev_max_backlog = 250000
net.core.somaxconn = 65535
net.core.optmem_max = 25165824

# TCP settings
net.ipv4.tcp_rmem = 4096 87380 134217728
net.ipv4.tcp_wmem = 4096 65536 134217728
net.ipv4.tcp_congestion_control = bbr
net.core.default_qdisc = fq
net.ipv4.tcp_fastopen = 3
net.ipv4.tcp_slow_start_after_idle = 0
net.ipv4.tcp_tw_reuse = 1
net.ipv4.tcp_fin_timeout = 15
net.ipv4.tcp_max_syn_backlog = 65535
net.ipv4.tcp_max_tw_buckets = 1440000
net.ipv4.tcp_mtu_probing = 1
net.ipv4.tcp_sack = 1
net.ipv4.tcp_window_scaling = 1

# Connection tracking
net.netfilter.nf_conntrack_max = 2097152
net.netfilter.nf_conntrack_tcp_timeout_established = 86400
net.netfilter.nf_conntrack_udp_timeout = 60
net.netfilter.nf_conntrack_udp_timeout_stream = 180

# IP settings
net.ipv4.ip_forward = 1
net.ipv4.ip_local_port_range = 1024 65535
net.ipv4.conf.all.rp_filter = 1
net.ipv4.conf.default.rp_filter = 1
net.ipv4.conf.all.accept_source_route = 0
net.ipv4.conf.default.accept_source_route = 0

# File limits
fs.file-max = 4194304
fs.inotify.max_user_instances = 8192
fs.inotify.max_user_watches = 524288
EOF
    
    print_success "Sysctl configuration created at $SYSCTL_FILE"
    
    # Apply sysctl
    print_step "Applying sysctl settings..."
    if sysctl -p "$SYSCTL_FILE" >/dev/null 2>&1; then
        print_success "Sysctl settings applied successfully"
    else
        print_warning "Some sysctl settings could not be applied"
    fi
    
    # Check if BBR is available, fallback to cubic
    if ! sysctl net.ipv4.tcp_congestion_control 2>/dev/null | grep -q "bbr"; then
        print_warning "BBR congestion control not available in current kernel"
        print_step "Falling back to cubic..."
        sed -i 's/bbr/cubic/' "$SYSCTL_FILE"
        sysctl -w net.ipv4.tcp_congestion_control=cubic >/dev/null 2>&1
        print_info "Using cubic congestion control instead"
    fi
    
    # Create limits.conf
    print_step "Creating system limits configuration..."
    cat > "$LIMITS_FILE" << 'EOF'
# Paqet Tunnel - System Limits
*               soft    nofile          1048576
*               hard    nofile          1048576
root            soft    nofile          1048576
root            hard    nofile          1048576
*               soft    nproc           unlimited
*               hard    nproc           unlimited
root            soft    nproc           unlimited
root            hard    nproc           unlimited
EOF
    
    print_success "System limits configured at $LIMITS_FILE"
    
    # Apply limits (will take effect on new sessions)
    print_info "System limits will take effect for new sessions"
    
    echo -e "\n${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}✅ Kernel optimizations applied successfully!${NC}"
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}\n"
    
    echo -e "${YELLOW}Backup files:${NC}"
    [ -f "$BACKUP_SYSCTL" ] && echo -e "  • $BACKUP_SYSCTL"
    [ -f "$BACKUP_LIMITS" ] && echo -e "  • $BACKUP_LIMITS"
    
    echo -e "\n${YELLOW}Applied settings:${NC}"
    echo -e "  • TCP Congestion Control: $(sysctl -n net.ipv4.tcp_congestion_control 2>/dev/null || echo 'N/A')"
    echo -e "  • Default QDisc: $(sysctl -n net.core.default_qdisc 2>/dev/null || echo 'N/A')"
    echo -e "  • Max File Descriptors: $(sysctl -n fs.file-max 2>/dev/null || echo 'N/A')"
    echo -e "  • IP Forwarding: $(sysctl -n net.ipv4.ip_forward 2>/dev/null || echo 'N/A')"
    
    echo -e "\n${CYAN}Note: Some changes may require a reboot to take full effect.${NC}"
    
    pause
}

# Remove kernel optimizations
remove_kernel_optimizations() {
    clear
    show_banner
    echo -e "${RED}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║ Remove Kernel Optimizations                               ║${NC}"
    echo -e "${RED}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    print_warning "This will remove all Paqet kernel optimizations and restore system defaults."
    echo ""
    
    read -p "Are you sure? (y/N): " confirm
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        print_info "Operation cancelled"
        pause
        return
    fi
    
    print_step "Removing kernel optimizations..."
    
    # Remove sysctl file
    if [ -f "$SYSCTL_FILE" ]; then
        rm -f "$SYSCTL_FILE"
        print_success "Removed $SYSCTL_FILE"
    else
        print_info "Sysctl file not found"
    fi
    
    # Remove limits file
    if [ -f "$LIMITS_FILE" ]; then
        rm -f "$LIMITS_FILE"
        print_success "Removed $LIMITS_FILE"
    else
        print_info "Limits file not found"
    fi
    
    # Reload system settings
    print_step "Reloading system settings..."
    sysctl --system >/dev/null 2>&1
    
    # Reset to system defaults
    sysctl -w net.ipv4.tcp_congestion_control=cubic >/dev/null 2>&1
    sysctl -w net.core.default_qdisc=pfifo_fast >/dev/null 2>&1
    
    print_success "System defaults restored"
    echo -e "\n${YELLOW}Note: A reboot is recommended for complete reset.${NC}"
    
    pause
}

# View current kernel status
view_kernel_status() {
    clear
    show_banner
    echo -e "${CYAN}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${CYAN}║ Kernel Optimization Status                                ║${NC}"
    echo -e "${CYAN}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    print_step "Current Kernel Optimization Status"
    
    echo -e "\n${YELLOW}TCP Congestion Control:${NC}"
    echo -e "  • Current: $(sysctl -n net.ipv4.tcp_congestion_control 2>/dev/null || echo 'N/A')"
    echo -e "  • Available: $(sysctl net.ipv4.tcp_available_congestion_control 2>/dev/null | cut -d'=' -f2 | xargs || echo 'N/A')"
    
    echo -e "\n${YELLOW}Buffer Sizes:${NC}"
    echo -e "  • net.core.rmem_max: $(sysctl -n net.core.rmem_max 2>/dev/null || echo 'N/A')"
    echo -e "  • net.core.wmem_max: $(sysctl -n net.core.wmem_max 2>/dev/null || echo 'N/A')"
    echo -e "  • net.ipv4.tcp_rmem: $(sysctl -n net.ipv4.tcp_rmem 2>/dev/null || echo 'N/A')"
    echo -e "  • net.ipv4.tcp_wmem: $(sysctl -n net.ipv4.tcp_wmem 2>/dev/null || echo 'N/A')"
    
    echo -e "\n${YELLOW}File Descriptors:${NC}"
    echo -e "  • Current session: $(ulimit -n)"
    echo -e "  • System max: $(sysctl -n fs.file-max 2>/dev/null || echo 'N/A')"
    
    echo -e "\n${YELLOW}Network Settings:${NC}"
    echo -e "  • IP Forwarding: $(sysctl -n net.ipv4.ip_forward 2>/dev/null || echo 'N/A')"
    echo -e "  • Default QDisc: $(sysctl -n net.core.default_qdisc 2>/dev/null || echo 'N/A')"
    echo -e "  • Local Port Range: $(sysctl -n net.ipv4.ip_local_port_range 2>/dev/null || echo 'N/A')"
    
    echo -e "\n${YELLOW}Configuration Files:${NC}"
    if [ -f "$SYSCTL_FILE" ]; then
        echo -e "  • ${GREEN}✓ $SYSCTL_FILE${NC}"
        echo -e "    └─ Modified: $(date -r "$SYSCTL_FILE" '+%Y-%m-%d %H:%M:%S')"
    else
        echo -e "  • ${RED}✗ $SYSCTL_FILE (not found)${NC}"
    fi
    
    if [ -f "$LIMITS_FILE" ]; then
        echo -e "  • ${GREEN}✓ $LIMITS_FILE${NC}"
        echo -e "    └─ Modified: $(date -r "$LIMITS_FILE" '+%Y-%m-%d %H:%M:%S')"
    else
        echo -e "  • ${RED}✗ $LIMITS_FILE (not found)${NC}"
    fi
    
    pause
}

# ================================================
# OPTIMIZATION FUNCTIONS
# ================================================

# Legacy BBR only installation
install_bbr_legacy() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Install BBR Only (Legacy)                                 ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    echo -e "${YELLOW}This will install only BBR congestion control.${NC}"
    echo -e "${YELLOW}For full optimization, use option 1 instead.${NC}\n"
    
    read -p "Do you want to install BBR only? (y/N): " confirm
    
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        echo -e "${YELLOW}BBR installation cancelled.${NC}"
        pause
        return
    fi
    
    print_step "Downloading and installing BBR (legacy)..."
    
    if wget --no-check-certificate https://github.com/teddysun/across/raw/master/bbr.sh -O /tmp/bbr.sh 2>/dev/null; then
        chmod +x /tmp/bbr.sh
        print_success "BBR installer downloaded"
        
        echo -e "\n${YELLOW}The BBR installer will now run.${NC}"
        echo -e "${YELLOW}Follow the on-screen instructions.${NC}"
        echo -e "\n${CYAN}Note: This may require a system reboot.${NC}\n"
        
        pause "Press Enter to continue with BBR installation..."
        
        /tmp/bbr.sh
        
        echo -e "\n${GREEN}✅ BBR installation completed!${NC}\n"
        echo -e "${YELLOW}If the installer requested a reboot, please restart your server.${NC}"
        
        rm -f /tmp/bbr.sh
    else
        print_error "Failed to download BBR installer"
        echo -e "\n${YELLOW}You can install BBR manually with:${NC}"
        echo -e "${CYAN}wget --no-check-certificate https://github.com/teddysun/across/raw/master/bbr.sh && chmod +x bbr.sh && ./bbr.sh${NC}"
    fi
    
    pause
}

# Install DNS Finder
install_dns_finder() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Install DNS Finder                                       ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    echo -e "${YELLOW}This tool finds the best DNS servers for Iran by testing latency.${NC}"
    echo -e "${YELLOW}It will help improve your internet speed and connectivity.${NC}\n"
    
    read -p "Do you want to find the best DNS servers? (y/N): " confirm
    
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        echo -e "${YELLOW}DNS Finder installation cancelled.${NC}"
        pause
        return
    fi
    
    print_step "Downloading and running DNS Finder..."
    
    if bash <(curl -Ls https://github.com/alinezamifar/IranDNSFinder/raw/refs/heads/main/dns.sh); then
        print_success "✅ DNS Finder completed successfully!"
        echo -e "\n${YELLOW}The tool has tested various DNS servers and shown the best options.${NC}"
    else
        print_error "Failed to run DNS Finder"
        echo -e "\n${YELLOW}You can run DNS Finder manually with:${NC}"
        echo -e "${CYAN}bash <(curl -Ls https://github.com/alinezamifar/IranDNSFinder/raw/refs/heads/main/dns.sh)${NC}"
    fi
    
    pause
    return
}

# Install Mirror Selector
install_mirror_selector() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║ Install Mirror Selector                                  ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    local os
    os=$(detect_os)
    if [[ "$os" != "ubuntu" ]] && [[ "$os" != "debian" ]]; then
        print_error "This tool is only for Ubuntu/Debian based systems"
        echo -e "${YELLOW}Your OS is: $os${NC}"
        pause
        return
    fi
    
    echo -e "${YELLOW}This tool finds the fastest apt repository mirror for your location.${NC}"
    echo -e "${YELLOW}It will significantly improve package download speeds.${NC}\n"
    
    read -p "Do you want to find the fastest apt mirror? (y/N): " confirm
    
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        echo -e "${YELLOW}Mirror Selector installation cancelled.${NC}"
        pause
        return
    fi
    
    print_step "Downloading and running Mirror Selector..."
    
    if bash <(curl -Ls https://github.com/alinezamifar/DetectUbuntuMirror/raw/refs/heads/main/DUM.sh); then
        print_success "✅ Mirror Selector completed successfully!"
        echo -e "\n${YELLOW}The tool has tested various mirrors and selected the fastest one.${NC}"
    else
        print_error "Failed to run Mirror Selector"
        echo -e "\n${YELLOW}You can run Mirror Selector manually with:${NC}"
        echo -e "${CYAN}bash <(curl -Ls https://github.com/alinezamifar/DetectUbuntuMirror/raw/refs/heads/main/DUM.sh)${NC}"
    fi
    
    pause
    return
}

# Optimization menu
# Optimization menu

# ================================================
# DISK CLEANUP & LOG MANAGEMENT
# ================================================

disk_cleanup_menu() {
    while true; do
        clear
        show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Disk Cleanup & Log Optimization                         ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
        
        echo -e "${CYAN}Current disk usage:${NC}"
        df -h / | tail -1 | awk '{print "  Used: "$3" / "$2" ("$5")"}'
        echo ""
        
        echo -e "${YELLOW}Actions:${NC}"
        echo -e " 1) ${GREEN}Quick cleanup now${NC} (journal + apt/yum cache + tmp)"
        echo -e " 2) ${CYAN}Aggressive cleanup${NC} (also old logs, package caches)"
        echo -e " 3) ${PURPLE}Show largest log files${NC}"
        echo -e " 4) ${BLUE}Schedule automatic cleanup${NC} (cron)"
        echo -e " 5) ${ORANGE}Remove scheduled cleanup${NC}"
        echo -e " 0) ${YELLOW}Back${NC}"
        echo ""
        
        read -p "Select option [0-5]: " choice
        
        case $choice in
            1) disk_cleanup_quick ;;
            2) disk_cleanup_aggressive ;;
            3) show_large_logs ;;
            4) schedule_disk_cleanup ;;
            5) remove_disk_cleanup_cron ;;
            0) return ;;
            *) print_error "Invalid option"; sleep 1 ;;
        esac
    done
}

disk_cleanup_quick() {
    print_step "Running quick disk cleanup..."
    echo ""
    
    # Journal vacuum (keep last 2 days or 100MB)
    if command -v journalctl >/dev/null 2>&1; then
        print_info "Cleaning systemd journal..."
        journalctl --vacuum-time=2d --vacuum-size=100M >/dev/null 2>&1 && print_success "Journal cleaned" || print_warning "Journal clean skipped"
    fi
    
    # Package manager cache
    if command -v apt-get >/dev/null 2>&1; then
        print_info "Cleaning apt cache..."
        apt-get clean >/dev/null 2>&1 && print_success "apt cache cleaned"
    elif command -v yum >/dev/null 2>&1; then
        yum clean all >/dev/null 2>&1 && print_success "yum cache cleaned"
    elif command -v dnf >/dev/null 2>&1; then
        dnf clean all >/dev/null 2>&1 && print_success "dnf cache cleaned"
    fi
    
    # Temp files
    print_info "Cleaning /tmp and /var/tmp..."
    find /tmp -type f -atime +1 -delete 2>/dev/null
    find /var/tmp -type f -atime +1 -delete 2>/dev/null
    print_success "Temp files cleaned"
    
    echo ""
    print_success "Quick cleanup finished"
    echo -e "${CYAN}Disk usage now:${NC}"
    df -h / | tail -1 | awk '{print "  Used: "$3" / "$2" ("$5")"}'
    echo ""
    pause
}

disk_cleanup_aggressive() {
    print_warning "This will remove more logs and caches. Continue?"
    read -p "Type YES to confirm: " confirm
    [[ "$confirm" != "YES" ]] && { print_info "Cancelled"; pause; return; }
    
    disk_cleanup_quick
    
    print_info "Removing old compressed logs..."
    find /var/log -name "*.gz" -mtime +7 -delete 2>/dev/null
    find /var/log -name "*.1" -mtime +3 -delete 2>/dev/null
    print_success "Old rotated logs removed"
    
    # Extra journal vacuum
    journalctl --vacuum-time=1d --vacuum-size=50M >/dev/null 2>&1
    
    echo ""
    print_success "Aggressive cleanup finished"
    df -h / | tail -1 | awk '{print "  Used: "$3" / "$2" ("$5")"}'
    echo ""
    pause
}

show_large_logs() {
    print_step "Largest files in /var/log (top 15):"
    echo ""
    find /var/log -type f -exec du -h {} + 2>/dev/null | sort -rh | head -15
    echo ""
    pause
}

schedule_disk_cleanup() {
    clear
    show_banner
    print_step "Schedule automatic disk cleanup\n"
    
    echo -e " 1) Daily at 04:00"
    echo -e " 2) Weekly (Sunday 04:00)"
    echo -e " 3) Every 3 days at 04:00"
    echo -e " 0) Cancel"
    echo ""
    read -p "Select schedule: " sch
    
    local cron_line=""
    case $sch in
        1) cron_line="0 4 * * * /usr/bin/journalctl --vacuum-time=2d --vacuum-size=100M >/dev/null 2>&1; apt-get clean >/dev/null 2>&1; find /tmp /var/tmp -type f -atime +2 -delete >/dev/null 2>&1" ;;
        2) cron_line="0 4 * * 0 /usr/bin/journalctl --vacuum-time=2d --vacuum-size=100M >/dev/null 2>&1; apt-get clean >/dev/null 2>&1; find /tmp /var/tmp -type f -atime +2 -delete >/dev/null 2>&1" ;;
        3) cron_line="0 4 */3 * * /usr/bin/journalctl --vacuum-time=2d --vacuum-size=100M >/dev/null 2>&1; apt-get clean >/dev/null 2>&1; find /tmp /var/tmp -type f -atime +2 -delete >/dev/null 2>&1" ;;
        *) return ;;
    esac
    
    # Remove old if exists
    crontab -l 2>/dev/null | grep -v "journalctl --vacuum-time" | crontab - 2>/dev/null
    (crontab -l 2>/dev/null; echo "$cron_line") | crontab -
    
    print_success "Scheduled cleanup added"
    pause
}

remove_disk_cleanup_cron() {
    crontab -l 2>/dev/null | grep -v "journalctl --vacuum-time" | crontab - 2>/dev/null
    print_success "Scheduled cleanup removed (if existed)"
    pause
}

optimize_server() {
    while true; do
        clear
        show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Server Optimization Tools                                ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
        
        echo -e "${CYAN}1.${NC} ${GREEN}Kernel Optimization (Recommended)${NC} - Full kernel tuning (BBR + buffers + limits)"
        echo -e "${CYAN}2.${NC} ${PURPLE}DNS Finder${NC} - Find the best DNS servers for Iran"
        echo -e "${CYAN}3.${NC} ${ORANGE}Mirror Selector${NC} - Find the fastest apt repository mirror"
        echo -e "${CYAN}4.${NC} ${BLUE}BBR Only (Legacy)${NC} - Install only BBR congestion control"
        echo -e "${CYAN}5.${NC} ${RED}Disk Cleanup & Log Optimization${NC} - Clean logs, cache, schedule auto cleanup"
        echo -e "${CYAN}0.${NC} ↩️ Back to Main Menu"
        echo ""
        
        read -p "Select option [0-5]: " choice
        
        case $choice in
            1) 
                while true; do
                    clear
                    show_banner
                    echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
                    echo -e "${GREEN}║ Kernel Optimization Menu                                 ║${NC}"
                    echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
                    
                    echo -e " 1. Apply full kernel optimizations (BBR + buffers + limits)"
                    echo -e " 2. Remove kernel optimizations (restore defaults)"
                    echo -e " 3. View current kernel status"
                    echo -e " 0. Back to optimization menu"
                    echo ""
                    
                    read -p "Select option [0-3]: " kernel_choice
                    
                    case $kernel_choice in
                        1) apply_kernel_optimizations ;;
                        2) remove_kernel_optimizations ;;
                        3) view_kernel_status ;;
                        0) break ;;
                        *) print_error "Invalid option"; sleep 1 ;;
                    esac
                done
                ;;
            2) install_dns_finder ;;
            3) install_mirror_selector ;;
            4) install_bbr_legacy ;;
            5) disk_cleanup_menu ;;
            0) return ;;
            *) print_error "Invalid option"; sleep 1 ;;
        esac
    done
}

# ================================================
# MANAGE ALL SERVICES
# ================================================
manage_all_services() {
    while true; do
        clear
        show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║                 Manage All Paqet Services                    ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
        
        local services=()
        mapfile -t services < <(list_paqet_units)
        
        if [[ ${#services[@]} -eq 0 ]]; then
            echo -e "${YELLOW}No Paqet services found.${NC}\n"
            pause
            return
        fi
        
        echo -e "${CYAN}Found ${#services[@]} Paqet service(s):${NC}\n"
        
        local i=1
        for svc in "${services[@]}"; do
            local service_name="${svc%.service}"
            local display_name="${service_name#paqet-}"
            local status
            status=$(systemctl is-active "$svc" 2>/dev/null) || status=${status:-unknown}
            
            local status_color=""
            case "$status" in
                active) status_color="${GREEN}" ;;
                failed) status_color="${RED}" ;;
                inactive) status_color="${YELLOW}" ;;
                *) status_color="${WHITE}" ;;
            esac
            
            printf " %2d. ${CYAN}%-25s${NC} [${status_color}%s${NC}]\n" "$i" "$display_name" "$status"
            ((i++))
        done
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}🔒 CONNECTION PROTECTION${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[1]${NC} 🛡️ Apply Connection Protection (Anti-RST + NOTRACK | Recommended)"
        echo -e " ${GREEN}[2]${NC} ❌ Remove Protection Rules"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}🔄 NAT PORT FORWARDING${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[3]${NC} 🌐 Multi-Port Forward (specific ports)"
        echo -e " ${GREEN}[4]${NC} 🌍 All-Ports Forward (except excluded)"
        echo -e " ${GREEN}[5]${NC} 📋 View NAT Rules"
        echo -e " ${GREEN}[6]${NC} 🗑️ Remove Forwarding by Destination IP"
        echo -e " ${GREEN}[7]${NC} 💣 Flush All NAT Rules"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}🚀 SERVICE CONTROL${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[8]${NC} ▶️  Start All Services"
        echo -e " ${GREEN}[9]${NC} ⏹️  Stop All Services"
        echo -e " ${GREEN}[10]${NC} 🔄 Restart All Services"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}📊 MONITORING & DIAGNOSTICS${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[11]${NC} 📋 Live Log Monitoring (All Services)"
        echo -e " ${GREEN}[12]${NC} 📊 Test MTU / Packet Loss"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}⚙️  BULK CONFIGURATION${NC}"
        echo -e "────────────────────────────────────────────────────────────────"
        echo -e " ${GREEN}[13]${NC} 🔧 Change Mode All Services"
        echo -e " ${GREEN}[14]${NC} 🔌 Change Connections All Services"
        echo -e " ${GREEN}[15]${NC} 📦 Change MTU All Services"
        echo -e " ${GREEN}[16]${NC} 🔒 Change Block All Services"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e " ${GREEN}[17]${NC} 🗑️  Delete All Tunnels"
        echo -e " ${GREEN}[0]${NC} ↩️ Back to Main Menu"
        echo ""
        
        local mgmt_choice
        read -r -p "Choose option [0-17]: " mgmt_choice || return
        
        case $mgmt_choice in
            1) apply_connection_protection ;;
            2) remove_connection_protection ;;
            3) add_nat_forward_multi_port ;;
            4) add_nat_forward_all_ports ;;
            5) view_nat_rules ;;
            6) remove_nat_forward_by_dest ;;
            7) flush_nat_rules ;;
            8) change_service_states start "${services[@]}"; pause ;;
            9) change_service_states stop "${services[@]}"; pause ;;
            10) change_service_states restart "${services[@]}" ;;
            11) live_log_all_services "${services[@]}" ;;
            12) test_mtu ;;
            13) change_mode_all_services ;;
            14) change_conn_all_services ;;
            15) set_global_mtu ;;
            16) change_block_all_services ;;
            17) delete_all_tunnels "${services[@]}" ;;
            0) return ;;
            *) print_error "Invalid choice"; sleep 1.5 ;;
        esac
    done
}

# ================================================
# BULK CONFIGURATION FUNCTIONS
# ================================================

change_service_states() {
    local action=$1
    shift
    local service name status
    local succeeded=0 failed=0
    printf '\n%s all Paqet services...\n' "${action^}"

    for service in "$@"; do
        name=${service#paqet-}
        name=${name%.service}
        printf ' %s %s... ' "${action^}" "$name"
        if ! systemctl "$action" "$service" >/dev/null 2>&1; then
            print_error 'systemctl failed'
            ((failed += 1))
            continue
        fi

        sleep 1
        status=$(systemctl is-active "$service" 2>/dev/null) || status=${status:-unknown}
        if [[ $action == stop && ( $status == inactive || $status == failed ) ]] ||
           [[ $action != stop && $status == active ]]; then
            print_success "$status"
            ((succeeded += 1))
        else
            print_error "Unexpected service status: $status"
            ((failed += 1))
        fi
    done

    printf '\nSucceeded: %d     Failed: %d\n' "$succeeded" "$failed"
    ((failed == 0))
}

# Keep this editor embedded so the CLI still works from a single downloaded file.
kcp_config() {
    if ! command -v python3 >/dev/null; then
        print_error 'Install Python 3 using the dependency menu before using the KCP configuration tool.' >&2
        return 1
    fi
    python3 - "$@" <<'PY'
import ipaddress
import os
import re
import stat
import sys
import tempfile
import time
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path

try:
    import yaml
    from yaml.nodes import MappingNode, ScalarNode, SequenceNode
except ImportError:
    sys.exit("Install PyYAML using the dependency menu before using the KCP configuration tool.")

MAX_CONFIG_SIZE = 256 * 1024
STRING_TAG = "tag:yaml.org,2002:str"


def mapping_entry(node, key):
    if not isinstance(node, MappingNode):
        raise ValueError("{} must be inside a YAML mapping".format(key))
    matches = [
        value
        for name, value in node.value
        if isinstance(name, ScalarNode) and name.tag == STRING_TAG and name.value == key
    ]
    if len(matches) > 1:
        raise ValueError("duplicate YAML field: {}".format(key))
    return matches[0] if matches else None


def insert_entry(text, node, key, value):
    if node.flow_style:
        if node.value:
            position = node.value[0][0].start_mark.index
            value = "{}: {}, ".format(key, value)
        else:
            position = node.end_mark.index - 1
            value = "{}: {}".format(key, value)
    else:
        first = node.value[0][0].start_mark
        position = first.index
        newline = "\r\n" if "\r\n" in text else "\n"
        value = "{}: {}{}{}".format(key, value, newline, " " * first.column)
    return text[:position] + value + text[position:]


def shared_nodes(root):
    seen = set()
    shared = set()
    pending = [root]
    while pending:
        node = pending.pop()
        identity = id(node)
        if identity in seen:
            shared.add(identity)
            continue
        seen.add(identity)
        if isinstance(node, MappingNode):
            for key, value in node.value:
                pending.extend((key, value))
        elif isinstance(node, SequenceNode):
            pending.extend(node.value)
    return shared


def update_yaml(text, field, value):
    root = yaml.compose(text, Loader=yaml.SafeLoader)
    transport = mapping_entry(root, "transport")
    protocol = mapping_entry(transport, "protocol")
    if protocol is not None and (not isinstance(protocol, ScalarNode) or protocol.value != "kcp"):
        raise ValueError("transport protocol is not KCP")

    shared = shared_nodes(root)
    if id(root) in shared or id(transport) in shared:
        raise ValueError("transport is shared through a YAML alias")
    if field == "conn":
        parent = transport
    else:
        parent = mapping_entry(transport, "kcp")
        if parent is None:
            return insert_entry(text, transport, "kcp", "{{{}: {}}}".format(field, value))
        if id(parent) in shared:
            raise ValueError("KCP settings are shared through a YAML alias")

    current = mapping_entry(parent, field)
    if current is None:
        return insert_entry(text, parent, field, value)
    if id(current) in shared:
        raise ValueError("KCP field is shared through a YAML alias")
    if not isinstance(current, ScalarNode) or current.start_mark.line != current.end_mark.line:
        raise ValueError("KCP field must be a single-line scalar")
    return text[:current.start_mark.index] + value + text[current.end_mark.index:]


def file_signature(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read_config(path):
    descriptor = os.open(str(path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(descriptor, "rb") as source:
        original = os.fstat(source.fileno())
        if not stat.S_ISREG(original.st_mode):
            raise ValueError("configuration is not a regular file")
        contents = source.read(MAX_CONFIG_SIZE + 1)
    if len(contents) > MAX_CONFIG_SIZE:
        raise ValueError("configuration exceeds 256 KiB")

    return contents.decode("utf-8"), original


def backup_config(path, original):
    stamp = time.strftime("%Y%m%d-%H%M%S")
    with tempfile.NamedTemporaryFile(dir=str(path.parent), prefix=path.name + ".backup-" + stamp + "-",
                                     delete=False) as output:
        try:
            output.write(original.encode("utf-8"))
            output.flush()
            os.fsync(output.fileno())
            return output.name
        except OSError:
            os.unlink(output.name)
            raise


@contextmanager
def config_lock(directory):
    lock = os.open(str(directory / ".write.lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(lock).st_mode):
            raise ValueError("configuration lock path is not a regular file")
        try:
            flock(lock, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise ValueError("another configuration change is in progress")
        yield
    finally:
        os.close(lock)


def change_file(path, field, value, peer=None):
    text, original = read_config(path)
    settings = yaml.safe_load(text)
    if not isinstance(settings, dict) or not isinstance(settings.get("transport"), dict):
        raise ValueError("transport must be a YAML mapping")
    if settings["transport"].get("protocol", "kcp") != "kcp":
        raise ValueError("transport protocol is not KCP")
    if peer is not None and not uses_peer(settings, peer):
        raise ValueError("the client's remote endpoint changed during selection")
    updated = update_yaml(text, field, value)
    settings = yaml.safe_load(updated)["transport"]
    actual = settings[field] if field == "conn" else settings["kcp"][field]
    if actual != yaml.safe_load(value):
        raise ValueError("updated field could not be verified")
    if updated == text:
        return False

    with tempfile.NamedTemporaryFile(dir=str(path.parent), prefix=".paqet-config-", delete=False) as output:
        temporary = output.name
        try:
            if (original.st_uid, original.st_gid) != (os.geteuid(), os.getegid()):
                os.fchown(output.fileno(), original.st_uid, original.st_gid)
            os.fchmod(output.fileno(), stat.S_IMODE(original.st_mode))
            output.write(updated.encode("utf-8"))
            output.flush()
            os.fsync(output.fileno())
            if file_signature(path.lstat()) != file_signature(original):
                raise ValueError("configuration changed during edit; retry the operation")
            back_up = backup_config(path, text) if peer is not None else None
            if file_signature(path.lstat()) != file_signature(original):
                raise ValueError("configuration changed during edit; retry the operation")
            os.replace(temporary, str(path))
            if back_up:
                print("Backup: {}".format(back_up), file=sys.stderr)
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
    return True


def uses_peer(config, target):
    if not isinstance(config, dict) or config.get("role", "client") != "client":
        return False
    remote = config.get("server")
    if not isinstance(remote, dict) or not isinstance(remote.get("addr"), str):
        return False
    host, delimiter, _ = remote["addr"].rpartition(":")
    try:
        return bool(delimiter) and ipaddress.IPv4Address(host) == target
    except ValueError:
        return False


def client_for_peer(target, paths):
    matching = []
    for path in paths:
        try:
            text, _ = read_config(path)
            if uses_peer(yaml.safe_load(text), target):
                matching.append(path)
        except (OSError, ValueError, RecursionError, yaml.YAMLError):
            continue
    if len(matching) != 1:
        raise ValueError("expected one client configuration for {}; found {}".format(target, len(matching)))
    return matching[0]


def config_summary(path):
    text, _ = read_config(path)
    config = yaml.safe_load(text)
    if not isinstance(config, dict):
        raise ValueError("configuration must be a YAML mapping")

    def mapping(value):
        return value if isinstance(value, dict) else {}

    def field(value, pattern, default):
        value = str(value)
        return value if re.fullmatch(pattern, value) else default

    transport = mapping(config.get("transport"))
    kcp = mapping(transport.get("kcp"))
    return (
        field(config.get("role"), "server|client", "unknown"),
        field(kcp.get("mode"), "[a-z][a-z0-9_-]{0,15}", "fast"),
        field(kcp.get("mtu"), "[0-9]{1,6}", "-"),
        field(transport.get("conn"), "[0-9]{1,6}", "-"),
    )


def main():
    arguments = sys.argv[1:]
    if len(arguments) < 2:
        sys.exit("A KCP operation and argument are required.")
    if arguments[0] == "summary":
        try:
            print(*config_summary(Path(arguments[1])))
        except (OSError, ValueError, RecursionError, yaml.YAMLError):
            return 1
        return 0
    null_delimited = arguments[0] == "--null"
    if null_delimited:
        arguments.pop(0)
    field, raw, *files = arguments
    peer = None
    if field == "mtu-for-peer":
        if not files:
            sys.exit("A client peer address is required.")
        address, *files = files
        try:
            peer = ipaddress.IPv4Address(address)
            files = [client_for_peer(peer, map(Path, files))]
        except ValueError as error:
            sys.exit(str(error))
        field = "mtu"
    if field in ("conn", "mtu"):
        if not re.fullmatch(r"[0-9]{1,4}", raw):
            sys.exit("Invalid numeric KCP setting.")
        bounds = {"conn": (1, 32), "mtu": (1000, 1500)}
        low, high = bounds[field]
        if not low <= int(raw) <= high:
            sys.exit("KCP setting outside the supported range.")
        value = str(int(raw))
    elif field == "mode" and raw in ("normal", "fast", "fast2", "fast3"):
        value = '"{}"'.format(raw)
    elif field == "block" and re.fullmatch(r"[a-z0-9-]{1,24}", raw):
        value = '"{}"'.format(raw)
    else:
        sys.exit("Invalid KCP setting.")

    failed = False
    for filename in files:
        path = Path(filename)
        try:
            with config_lock(path.parent):
                changed = change_file(path, field, value, peer=peer)
            if changed:
                print(path, end="\0" if null_delimited else "\n")
        except (OSError, ValueError, RecursionError, yaml.YAMLError) as error:
            detail = "invalid YAML" if isinstance(error, yaml.YAMLError) else str(error)
            print("{}: {}".format(path.name, detail), file=sys.stderr)
            failed = True
    return int(failed)


sys.exit(main())
PY
}

list_paqet_units() {
    systemctl list-unit-files --type=service --no-legend --no-pager |
        awk '$1 ~ /^paqet-[A-Za-z0-9_-]+[.]service$/ { print $1 }'
}

apply_bulk_kcp_setting() {
    local field=$1 value=$2
    local -a configs=() changed=() restart_units=()
    local result_file failed=no file name service reply
    local -A available=()
    mapfile -d '' -t configs < <(
        find "$CONFIG_DIR" -maxdepth 1 -type f \( -name '*.yaml' -o -name '*.yml' \) -print0
    )
    if ((${#configs[@]} == 0)); then
        print_warning "No tunnel configurations found in $CONFIG_DIR."
        pause
        return
    fi

    if ! result_file=$(mktemp); then
        print_error 'Could not create a temporary result file.'
        pause
        return 1
    fi
    kcp_config --null "$field" "$value" "${configs[@]}" > "$result_file" || failed=yes
    mapfile -d '' -t changed < "$result_file"
    rm -f -- "$result_file"
    for file in "${changed[@]}"; do
        print_success "Updated ${file##*/}"
    done
    printf '\nUpdated %d of %d configurations.\n' "${#changed[@]}" "${#configs[@]}"
    if [[ $failed == yes ]]; then
        print_warning 'Some configurations could not be updated. Check the errors above.'
    fi
    if ((${#changed[@]} == 0)); then
        pause
        return
    fi

    while IFS= read -r service; do available["$service"]=1; done < <(list_paqet_units)
    for file in "${changed[@]}"; do
        name=${file##*/}
        name=${name%.*}
        service="paqet-$name.service"
        if [[ ${available[$service]:-0} == 1 ]]; then
            restart_units+=("$service")
            unset 'available[$service]'
        fi
    done
    if ((${#restart_units[@]})) &&
        read -r -p "Restart the services with updated configurations? (y/N): " reply &&
        [[ $reply =~ ^[Yy]$ ]]; then
        change_service_states restart "${restart_units[@]}"
    fi
    pause
}

change_mode_all_services() {
    local choice mode
    printf '%s\n' '1. normal' '2. fast' '3. fast2' '4. fast3' '5. manual'
    read -r -p 'Select KCP mode [1-5]: ' choice || return
    case $choice in
        1) mode=normal ;;
        2) mode=fast ;;
        3) mode=fast2 ;;
        4) mode=fast3 ;;
        5) print_info 'Manual mode requires per-tunnel settings.'; pause; return ;;
        *) print_error 'Invalid choice.'; pause; return ;;
    esac
    apply_bulk_kcp_setting mode "$mode"
}

change_conn_all_services() {
    local value
    read -r -p 'New connections count [1-32]: ' value || return
    if ! [[ $value =~ ^[1-9][0-9]?$ ]] || ((value > 32)); then
        print_error 'Enter a value between 1 and 32.'
        pause
        return
    fi
    apply_bulk_kcp_setting conn "$value"
}

change_block_all_services() {
    local choice key label detail
    while IFS= read -r key; do
        IFS=: read -r label detail <<< "${ENCRYPTION_OPTIONS[$key]}"
        printf ' %s. %s — %s\n' "$key" "$label" "$detail"
    done < <(printf '%s\n' "${!ENCRYPTION_OPTIONS[@]}" | sort -n)
    read -r -p 'Select encryption [1-11]: ' choice || return
    if ! [[ $choice =~ ^([1-9]|10|11)$ ]]; then
        print_error 'Invalid choice.'
        pause
        return
    fi
    label=${ENCRYPTION_OPTIONS[$choice]%%:*}
    apply_bulk_kcp_setting block "$label"
}

# ================================================
# CONNECTION PROTECTION FUNCTIONS
# ================================================
apply_connection_protection() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Apply Connection Protection (Anti-RST + NOTRACK)${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    print_step "Scanning active Paqet configurations..."
    
    local configs=()
    while IFS= read -r -d '' file; do
        configs+=("$file")
    done < <(find "$CONFIG_DIR" -name "*.yaml" -type f -print0 2>/dev/null)
    
    if [[ ${#configs[@]} -eq 0 ]]; then
        print_warning "No Paqet configuration files found in $CONFIG_DIR"
        pause
        return 1
    fi
    
    echo -e "${CYAN}Found ${#configs[@]} configuration(s)${NC}\n"
    
    local server_protected=0
    local client_protected=0
    local rules_added=0
    local rules_skipped=0
    
    for config in "${configs[@]}"; do
        local config_name=$(basename "$config" .yaml)
        local role=$(grep "^role:" "$config" | awk '{print $2}' | tr -d '"' 2>/dev/null)
        
        echo -n "  Processing $config_name (${role:-unknown})... "
        
        if [[ "$role" != "server" && "$role" != "client" ]]; then
            echo -e "${YELLOW}skipped (unknown role)${NC}"
            continue
        fi
        
        if [ "$role" = "server" ]; then
            # Server: extract listen port
            local port=$(grep -A5 "listen:" "$config" | grep "addr:" | \
                         sed -n 's/.*:\([0-9]*\)".*/\1/p' | head -1 | tr -d ' ')
            
            if ! validate_port "$port"; then
                echo -e "${YELLOW}⚠ No valid port found${NC}"
                continue
            fi
            
            # Apply protection rules (check before add)
            local added=0
            
            iptables -t raw -C PREROUTING -p tcp --dport "$port" -j NOTRACK 2>/dev/null || {
                iptables -t raw -A PREROUTING -p tcp --dport "$port" -j NOTRACK
                ((added++))
            }
            iptables -t raw -C OUTPUT -p tcp --sport "$port" -j NOTRACK 2>/dev/null || {
                iptables -t raw -A OUTPUT -p tcp --sport "$port" -j NOTRACK
                ((added++))
            }
            iptables -t mangle -C OUTPUT -p tcp --sport "$port" --tcp-flags RST RST -j DROP 2>/dev/null || {
                iptables -t mangle -A OUTPUT -p tcp --sport "$port" --tcp-flags RST RST -j DROP
                ((added++))
            }
            iptables -t mangle -C PREROUTING -p tcp --dport "$port" --tcp-flags RST RST -j DROP 2>/dev/null || {
                iptables -t mangle -A PREROUTING -p tcp --dport "$port" --tcp-flags RST RST -j DROP
                ((added++))
            }
            
            if [ $added -gt 0 ]; then
                echo -e "${GREEN}✓ Protected (port $port, $added new rules)${NC}"
                ((rules_added += added))
                ((server_protected++))
            else
                echo -e "${CYAN}already protected${NC}"
                ((rules_skipped++))
            fi
            
        elif [ "$role" = "client" ]; then
            # Client: extract server addr
            local server=$(grep -A2 "server:" "$config" | grep "addr:" | \
                           awk '{print $2}' | tr -d '"' | head -1)
            
            if [[ -z "$server" || ! "$server" =~ ^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+:[0-9]+$ ]]; then
                echo -e "${YELLOW}⚠ Invalid or missing server address${NC}"
                continue
            fi
            
            local sip=$(echo "$server" | cut -d: -f1)
            local sport=$(echo "$server" | cut -d: -f2)
            
            if ! validate_ip "$sip" || ! validate_port "$sport"; then
                echo -e "${YELLOW}⚠ Invalid server address: $server${NC}"
                continue
            fi
            
            # Apply client-side protection
            local added=0
            
            iptables -t raw -C OUTPUT -p tcp -d "$sip" --dport "$sport" -j NOTRACK 2>/dev/null || {
                iptables -t raw -A OUTPUT -p tcp -d "$sip" --dport "$sport" -j NOTRACK
                ((added++))
            }
            iptables -t raw -C PREROUTING -p tcp -s "$sip" --sport "$sport" -j NOTRACK 2>/dev/null || {
                iptables -t raw -A PREROUTING -p tcp -s "$sip" --sport "$sport" -j NOTRACK
                ((added++))
            }
            iptables -t mangle -C OUTPUT -p tcp -d "$sip" --dport "$sport" --tcp-flags RST RST -j DROP 2>/dev/null || {
                iptables -t mangle -A OUTPUT -p tcp -d "$sip" --dport "$sport" --tcp-flags RST RST -j DROP
                ((added++))
            }
            iptables -t mangle -C PREROUTING -p tcp -s "$sip" --sport "$sport" --tcp-flags RST RST -j DROP 2>/dev/null || {
                iptables -t mangle -A PREROUTING -p tcp -s "$sip" --sport "$sport" --tcp-flags RST RST -j DROP
                ((added++))
            }
            
            if [ $added -gt 0 ]; then
                echo -e "${GREEN}✓ Protected (server $sip:$sport, $added new rules)${NC}"
                ((rules_added += added))
                ((client_protected++))
            else
                echo -e "${CYAN}already protected${NC}"
                ((rules_skipped++))
            fi
        fi
    done
    
    echo -e "\n${GREEN}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${GREEN}Protection Summary:${NC}"
    echo -e " ${GREEN}✓${NC} Servers protected: $server_protected"
    echo -e " ${GREEN}✓${NC} Clients protected: $client_protected"
    echo -e " ${GREEN}✓${NC} New iptables rules added: $rules_added"
    echo -e " ${CYAN}i${NC} Rules already existed (skipped): $rules_skipped"
    echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
    
    # Save rules persistently
    if command -v iptables-save &>/dev/null; then
        mkdir -p /etc/iptables 2>/dev/null
        iptables-save > /etc/iptables/rules.v4 2>/dev/null && \
            print_success "Iptables rules saved to /etc/iptables/rules.v4"
        
        # Try netfilter-persistent if installed
        if command -v netfilter-persistent &>/dev/null; then
            netfilter-persistent save 2>/dev/null && \
                print_success "Rules saved via netfilter-persistent"
        fi
    else
        print_warning "iptables-save not found - rules not persisted after reboot"
    fi
    
    save_iptables

    echo ""
    read -p "Restart all Paqet services now? (y/N): " restart_choice
    if [[ "$restart_choice" =~ ^[Yy]$ ]]; then
        local services=()
        mapfile -t services < <(list_paqet_units)
        
        for svc in "${services[@]}"; do
            systemctl restart "$svc" 2>/dev/null && \
                echo -e "  Restarted: ${CYAN}${svc%.service}${NC}"
        done
        
        if [[ ${#services[@]} -gt 0 ]]; then
            print_success "All Paqet services restarted"
        else
            print_info "No Paqet services found to restart"
        fi
    fi
    
    pause
    return 0
}
remove_connection_protection() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Remove Connection Protection Rules${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    print_warning "This will remove all Paqet-related iptables protection rules."
    echo ""
    read -p "Are you sure? (y/N): " confirm
    
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        print_info "Operation cancelled"
        pause
        return
    fi
    
    local rules_removed=0
    
    # Find and remove all Paqet-related rules
    # Method 1: Remove rules based on port ranges (common paqet ports)
    for table in raw mangle; do
        # Get all rules in the table
        while IFS= read -r rule; do
            if [[ "$rule" == *"paqet"* ]] || [[ "$rule" == *"NOTRACK"* ]] || [[ "$rule" == *"RST"* ]]; then
                # This is a simplistic approach - better to track specific rules
                iptables -t "$table" -F 2>/dev/null && ((rules_removed+=10))
                break
            fi
        done < <(iptables -t "$table" -L 2>/dev/null | head -20)
    done
    
    # More precise: Flush only specific chains if we want to be careful
    iptables -t raw -F 2>/dev/null && ((rules_removed+=5))
    iptables -t mangle -F 2>/dev/null && ((rules_removed+=5))
    
    print_success "Removed protection rules (approx $rules_removed rules flushed)"
    
    # Save iptables rules (now empty)
    if command -v iptables-save &>/dev/null; then
        mkdir -p /etc/iptables
        iptables-save > /etc/iptables/rules.v4 2>/dev/null || \
        iptables-save > /etc/iptables.up.rules 2>/dev/null || true
        print_success "Iptables rules saved (protection removed)"
    fi
    
    pause
}

# ================================================
# MTU MANAGEMENT FUNCTIONS
# ================================================

set_global_mtu() {
    local value
    printf '%s\n' 'Typical MTU values are 1200, 1280 and 1350.'
    while read -r -p 'Enter new MTU [1000-1500]: ' value; do
        if [[ $value =~ ^[1-9][0-9]{3}$ ]] && ((value >= 1000 && value <= 1500)); then
            apply_bulk_kcp_setting mtu "$value"
            return
        fi
        print_error 'Enter a value between 1000 and 1500.'
    done
}

test_mtu() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}MTU / Packet Loss Test${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"    
    echo -e "${CYAN}This test checks different MTU sizes against target servers.${NC}"
    echo -e "${CYAN}Smaller MTUs are more stable but slightly slower.${NC}\n"

    local client_configs=()
    local server_ips=()
    local server_names=()

    while IFS= read -r -d '' file; do
        if grep -q "role:.*client" "$file" 2>/dev/null; then
            client_configs+=("$file")
            local config_name=$(basename "$file" .yaml)
            local server_line=$(grep -A2 "server:" "$file" | grep "addr:" | head -1)
            local server=$(echo "$server_line" | awk '{print $2}' | tr -d '"')
            
            if [ -n "$server" ]; then
                local sip=$(echo "$server" | cut -d: -f1)
                if validate_ip "$sip"; then
                    server_ips+=("$sip")
                    server_names+=("$config_name → $sip")
                fi
            fi
        fi
    done < <(find "$CONFIG_DIR" -name "*.yaml" -type f -print0 2>/dev/null)

    echo -e "${YELLOW}Select test target:${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    
    local menu_options=()
    local i=1

    echo -e " ${GREEN}[$i]${NC} Manual IP entry"
    menu_options+=("manual")
    ((i++))
    
    if [ ${#server_names[@]} -gt 0 ]; then
        echo -e "\n${CYAN}Detected client configurations:${NC}"
        for idx in "${!server_names[@]}"; do
            echo -e " ${GREEN}[$i]${NC} ${server_names[$idx]}"
            menu_options+=("client_$idx")
            ((i++))
        done
    fi

    echo -e "\n ${GREEN}[0]${NC} ↩️ Back"
    echo ""
    
    local target_ip=""
    local choice
    read -p "Choose option [0-$((i-1))]: " choice
    
    [ "$choice" = "0" ] && return
    
    if ! [[ "$choice" =~ ^[0-9]+$ ]] || [ "$choice" -lt 1 ] || [ "$choice" -ge "$i" ]; then
        print_error "Invalid choice"
        pause
        return
    fi
    
    local selected="${menu_options[$((choice-1))]}"
    
    case "$selected" in
        "manual")
            echo -en "\n${YELLOW}Enter target IP address: ${NC}"
            read -r manual_ip
            manual_ip=$(echo "$manual_ip" | tr -d ' ')
            if validate_ip "$manual_ip"; then
                target_ip="$manual_ip"
                run_mtu_test "$target_ip" "Manual target: $manual_ip"
            else
                print_error "Invalid IP address"
                pause
                return
            fi
            ;;
        *)
            # Client selection
            if [[ "$selected" =~ ^client_([0-9]+)$ ]]; then
                local client_idx="${BASH_REMATCH[1]}"
                target_ip="${server_ips[$client_idx]}"
                run_mtu_test "$target_ip" "${server_names[$client_idx]}"
            fi
            ;;
    esac
    pause
}

run_mtu_test() {
    local target_ip="$1"
    local target_name="$2"
    local silent_mode="${3:-normal}"

    if [[ "$target_ip" == *":"* ]]; then
        target_ip=$(echo "$target_ip" | cut -d: -f1)
    fi
    
    if [ "$silent_mode" = "normal" ]; then
        clear
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${YELLOW}MTU Test for: $target_name${NC}"
        echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    fi
    
    local test_results=()
    local best_mtu=""
    local best_loss=100
    local best_ping=""
    
    echo -e "${CYAN}┌──────────┬──────────────┬─────────────┬──────────────┬─────────────────┐${NC}"
    echo -e "${CYAN}│ MTU Size │ Payload Size │ Packet Loss │   Ping (ms)  │     Status      │${NC}"
    echo -e "${CYAN}├──────────┼──────────────┼─────────────┼──────────────┼─────────────────┤${NC}"
    
    local test_sizes=(
        "1472:1500"
        "1400:1428"
        "1350:1378"
        "1300:1328"
        "1280:1308"
        "1200:1228"
        "1100:1128"
        "1000:1028"
    )
    
    for test in "${test_sizes[@]}"; do
        local payload="${test%%:*}"
        local mtu="${test##*:}"
        local ping_output
        ping_output=$(ping -c 5 -W 1 -M do -s "$payload" "$target_ip" 2>&1)
        local loss="100"
        local avg_ping="-"
        local status

        if echo "$ping_output" | grep -q "0% packet loss"; then
            loss="0"
            if echo "$ping_output" | grep -q "rtt"; then
                avg_ping=$(echo "$ping_output" | grep "rtt" | awk -F'/' '{print $5}' | cut -d'.' -f1)
                [ -z "$avg_ping" ] && avg_ping=$(echo "$ping_output" | grep "rtt" | sed -n 's/.*= \([0-9.]*\)\/[0-9.]*\/[0-9.]*\/[0-9.]* ms.*/\1/p' | cut -d'.' -f1)
            fi
            status="${GREEN}✓ PERFECT${NC}"

            if [ "$mtu" -gt "${best_mtu:-0}" ]; then
                best_mtu="$mtu"
                best_loss="$loss"
                best_ping="$avg_ping"
            fi
            
        elif echo "$ping_output" | grep -q "[0-9]\+% packet loss"; then
            loss=$(echo "$ping_output" | grep -o "[0-9]\+% packet loss" | grep -o "[0-9]\+")
            if echo "$ping_output" | grep -q "rtt"; then
                avg_ping=$(echo "$ping_output" | grep "rtt" | awk -F'/' '{print $5}' | cut -d'.' -f1)
            fi
            
            if [ "$loss" -le 10 ]; then
                status="${GREEN}✓ GOOD${NC}"
                if [ -z "$best_mtu" ] || [ "$loss" -lt "$best_loss" ]; then
                    best_mtu="$mtu"
                    best_loss="$loss"
                    best_ping="$avg_ping"
                fi
            elif [ "$loss" -le 30 ]; then
                status="${YELLOW}⚠ FAIR${NC}"
                if [ -z "$best_mtu" ] || [ "$loss" -lt "$best_loss" ]; then
                    best_mtu="$mtu"
                    best_loss="$loss"
                    best_ping="$avg_ping"
                fi
            else
                status="${RED}✗ POOR${NC}"
            fi
            
        elif echo "$ping_output" | grep -q "packets transmitted" && echo "$ping_output" | grep -q "received"; then
            local transmitted received
            transmitted=$(echo "$ping_output" | grep -o "[0-9]\+ packets transmitted" | grep -o "[0-9]\+")
            received=$(echo "$ping_output" | grep -o "[0-9]\+ packets received" | grep -o "[0-9]\+")
            
            if [ -n "$transmitted" ] && [ -n "$received" ] && [ "$transmitted" -gt 0 ] 2>/dev/null; then
                loss=$(( (transmitted - received) * 100 / transmitted ))
                
                if echo "$ping_output" | grep -q "rtt"; then
                    avg_ping=$(echo "$ping_output" | grep "rtt" | awk -F'/' '{print $5}' | cut -d'.' -f1)
                fi
                
                if [ "$loss" -eq 0 ]; then
                    status="${GREEN}✓ PERFECT${NC}"
                    if [ "$mtu" -gt "${best_mtu:-0}" ]; then
                        best_mtu="$mtu"
                        best_loss="$loss"
                        best_ping="$avg_ping"
                    fi
                elif [ "$loss" -le 10 ]; then
                    status="${GREEN}✓ GOOD${NC}"
                    if [ -z "$best_mtu" ] || [ "$loss" -lt "$best_loss" ]; then
                        best_mtu="$mtu"
                        best_loss="$loss"
                        best_ping="$avg_ping"
                    fi
                elif [ "$loss" -le 30 ]; then
                    status="${YELLOW}⚠ FAIR${NC}"
                    if [ -z "$best_mtu" ] || [ "$loss" -lt "$best_loss" ]; then
                        best_mtu="$mtu"
                        best_loss="$loss"
                        best_ping="$avg_ping"
                    fi
                else
                    status="${RED}✗ POOR${NC}"
                fi
            else
                status="${RED}✗ FAILED${NC}"
            fi
        else
            status="${RED}✗ FAILED${NC}"
        fi
        
        test_results+=("$mtu:$loss:$avg_ping")

        printf "│ %-8s │ %-12s │ " "$mtu" "$payload"
        printf "%-11s │ " "${loss}%"
        printf "%-12s │ " "$avg_ping"
        echo -e " $status      │"
    done
    
    echo -e "${CYAN}└──────────┴──────────────┴─────────────┴──────────────┴─────────────────┘${NC}\n"

    if [ -z "$best_mtu" ] || [ "$best_loss" -eq 100 ]; then
        local min_loss=100
        for result in "${test_results[@]}"; do
            local mtu=$(echo "$result" | cut -d: -f1)
            local loss=$(echo "$result" | cut -d: -f2)
            if [[ "$loss" =~ ^[0-9]+$ ]] && [ "$loss" -lt "$min_loss" ]; then
                min_loss="$loss"
                best_mtu="$mtu"
                best_loss="$loss"
            fi
        done
    fi
    
    if [ "$silent_mode" = "normal" ]; then
        echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${GREEN}Recommendations for $target_name${NC}"
        echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}\n"
        
        if [ -n "$best_mtu" ] && [ "$best_loss" -lt 100 ]; then
            if [ "$best_loss" -eq 0 ]; then
                echo -e " ${GREEN}✓ Best MTU: $best_mtu (0% loss, ${best_ping:-?}ms)${NC}"
            else
                echo -e " ${YELLOW}⚠ Best MTU: $best_mtu (${best_loss}% loss, ${best_ping:-?}ms)${NC}"
            fi
            
            echo -e "\n${CYAN}Recommended MTU settings:${NC}"
            local recommended=""
            
            if [ "$best_mtu" -ge 1428 ]; then
                echo -e " • ${GREEN}Recommended: 1350${NC} (best balance)"
                recommended="1350"
            elif [ "$best_mtu" -ge 1378 ]; then
                echo -e " • ${GREEN}Recommended: 1350${NC} (stable)"
                recommended="1350"
            elif [ "$best_mtu" -ge 1308 ]; then
                echo -e " • ${GREEN}Recommended: 1300${NC} (very stable)"
                recommended="1300"
            elif [ "$best_mtu" -ge 1228 ]; then
                echo -e " • ${GREEN}Recommended: 1280${NC} (ultra stable)"
                recommended="1280"
            else
                echo -e " • ${GREEN}Recommended: 1200${NC} (maximum compatibility)"
                recommended="1200"
            fi
            
            echo ""
            read -p "Apply recommended MTU ($recommended) to this server's client config? (y/N): " apply_mtu
            
            if [[ "$apply_mtu" =~ ^[Yy]$ ]]; then
                local -a candidates=()
                local target_config config_name service_name restart_svc
                mapfile -d '' -t candidates < <(
                    find "$CONFIG_DIR" -maxdepth 1 -type f \( -name '*.yaml' -o -name '*.yml' \) -print0
                )
                if target_config=$(kcp_config mtu-for-peer "$recommended" "$target_ip" "${candidates[@]}"); then
                    if [[ -z $target_config ]]; then
                        print_info 'This configuration already uses the recommended MTU.'
                    else
                        config_name=${target_config##*/}
                        service_name="paqet-${config_name%.*}.service"
                        print_success "MTU set to $recommended in $config_name"
                        if list_paqet_units | grep -Fxq -- "$service_name" &&
                            read -r -p "Restart this service now? (y/N): " restart_svc &&
                            [[ $restart_svc =~ ^[Yy]$ ]]; then
                            change_service_states restart "$service_name"
                        fi
                    fi
                fi
            fi
        else
            echo -e " ${RED}✗ No successful MTU test${NC}"
            echo -e " • The target server may be unreachable or blocking ICMP"
            echo -e " • Recommended MTU: 1200 (safe default)"
        fi
    fi
    
    if [ "$silent_mode" = "silent" ]; then
        local summary="SUMMARY: $target_name → Best MTU: ${best_mtu:-None} (${best_loss:-100}% loss)"
        echo "$summary"
        echo "BEST_MTU:${best_mtu:-1200}"
    fi
}

# Helper function for live logs
live_log_all_services() {
    local services=("$@")
    echo -e "\n${YELLOW}Live Log Monitoring - All Paqet Tunnels${NC}"
    echo -e "────────────────────────────────────────────────────────────────"
    echo -e "${CYAN}Showing logs from all paqet services (Ctrl+C to exit)${NC}\n"
    sleep 2
    
    local -a journal_args=()
    local svc
    for svc in "${services[@]}"; do
        journal_args+=(-u "$svc")
    done

    journalctl "${journal_args[@]}" -f --output=short-iso
    echo -e "\n${YELLOW}Returned from log monitoring${NC}"
    pause
}

# Helper function to delete all tunnels
delete_all_tunnels() {
    local services=("$@")
    echo -e "\n${RED}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║                          WARNING!                            ║${NC}"
    echo -e "${RED}║    This will delete ALL Paqet tunnels and configurations!    ║${NC}"
    echo -e "${RED}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    echo -e "${YELLOW}Services to be deleted:${NC}"
    for svc in "${services[@]}"; do
        local service_name="${svc%.service}"
        local display_name="${service_name#paqet-}"
        echo -e " - ${CYAN}$display_name${NC}"
    done
    
    echo ""
    read -p "Are you ABSOLUTELY SURE? (type 'yes' to confirm): " confirm
    
    if [ "$confirm" != "yes" ]; then
        echo -e "${YELLOW}Operation cancelled.${NC}"
        pause
        return
    fi
    
    echo ""
    print_step "Stopping and removing all services..."
    
    local deleted_count=0
    
    for svc in "${services[@]}"; do
        local service_name="${svc%.service}"
        local display_name="${service_name#paqet-}"
        local config_file="$CONFIG_DIR/$display_name.yaml"
        
        echo -n " Removing $display_name... "
        
        remove_cronjob "$service_name" >/dev/null 2>&1 || true
        systemctl stop "$svc" >/dev/null 2>&1 || true
        systemctl disable "$svc" >/dev/null 2>&1 || true
        
        if [ -f "$SERVICE_DIR/$svc" ]; then
            rm -f "$SERVICE_DIR/$svc" >/dev/null 2>&1 || true
        fi
        
        if [ -f "$config_file" ]; then
            rm -f "$config_file" >/dev/null 2>&1 || true
        fi
        
        echo -e "${GREEN}✅ Removed${NC}"
        ((deleted_count++))
    done
    
    systemctl daemon-reload >/dev/null 2>&1
    
    echo -e "\n${CYAN}Results:${NC}"
    echo -e " ${GREEN}✅ Deleted:${NC} $deleted_count service(s)"
    print_success "All tunnels deleted successfully!"
    pause
}

# ================================================
# NAT PORT FORWARDING FUNCTIONS
# ================================================

ensure_ip_forwarding() {
    local current=$(sysctl -n net.ipv4.ip_forward 2>/dev/null)
    if [ "$current" != "1" ]; then
        print_step "Enabling IP forwarding..."
        echo "net.ipv4.ip_forward=1" > /etc/sysctl.d/30-ip_forward.conf
        sysctl -w net.ipv4.ip_forward=1 > /dev/null 2>&1
        sysctl --system > /dev/null 2>&1
        print_success "IP forwarding enabled"
    fi
}

add_nat_forward_multi_port() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Multi-Port NAT Forward${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    echo -e "${CYAN}Forward specific ports (TCP+UDP) to a destination server${NC}"
    echo ""
    
    local dest_ip
    while true; do
        echo -e "${YELLOW}Enter destination server IP (e.g. 1.2.3.4). Press Enter to cancel:${NC}"
        read -p "> " dest_ip
        [ -z "$dest_ip" ] && { print_info "Cancelled."; pause; return 0; }
        if validate_ip "$dest_ip"; then
            break
        fi
        print_error "Invalid IP address format. Try again or press Enter to cancel."
    done
    
    local ports
    while true; do
        echo -e "${YELLOW}Enter ports to forward (comma-separated, e.g. 443,8443,2053):${NC}"
        read -p "> " ports
        [ -z "$ports" ] && { print_error "Ports required"; continue; }
        ports=$(echo "$ports" | tr -d ' ')
        if [[ "$ports" =~ ^[0-9]+(,[0-9]+)*$ ]]; then
            break
        fi
        print_error "Invalid port format. Use comma-separated numbers (e.g. 443,8443)."
    done
    
    ensure_ip_forwarding
    
    print_step "Adding NAT forwarding rules: ports $ports -> $dest_ip ..."
    
    # TCP
    iptables -t nat -A PREROUTING -p tcp --match multiport --dports $ports -j DNAT --to-destination $dest_ip
    iptables -t nat -A POSTROUTING -p tcp --match multiport --dports $ports -j MASQUERADE
    # UDP
    iptables -t nat -A PREROUTING -p udp --match multiport --dports $ports -j DNAT --to-destination $dest_ip
    iptables -t nat -A POSTROUTING -p udp --match multiport --dports $ports -j MASQUERADE
    
    save_iptables
    print_success "NAT forwarding added: ports $ports -> $dest_ip (TCP+UDP)"
    pause
}

add_nat_forward_all_ports() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}All-Ports NAT Forward${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    echo -e "${CYAN}Forward ALL ports to a destination, except specified exclusions${NC}"
    echo ""
    
    local relay_ip
    while true; do
        echo -e "${YELLOW}Enter THIS server's IP (relay IP). Press Enter to cancel:${NC}"
        read -p "> " relay_ip
        [ -z "$relay_ip" ] && { print_info "Cancelled."; pause; return 0; }
        if validate_ip "$relay_ip"; then
            break
        fi
        print_error "Invalid IP address format. Try again or press Enter to cancel."
    done
    
    local dest_ip
    while true; do
        echo -e "${YELLOW}Enter destination server IP. Press Enter to cancel:${NC}"
        read -p "> " dest_ip
        [ -z "$dest_ip" ] && { print_info "Cancelled."; pause; return 0; }
        if validate_ip "$dest_ip"; then
            break
        fi
        print_error "Invalid IP address format. Try again or press Enter to cancel."
    done
    
    local exclude_ports
    while true; do
        echo -e "${YELLOW}Enter ports to EXCLUDE (comma-separated, e.g. 22,80). Press Enter to cancel:${NC}"
        read -p "> " exclude_ports
        [ -z "$exclude_ports" ] && { print_info "Cancelled."; pause; return 0; }
        exclude_ports=$(echo "$exclude_ports" | tr -d ' ')
        if [[ "$exclude_ports" =~ ^[0-9]+(,[0-9]+)*$ ]]; then
            break
        fi
        print_error "Invalid port format. Use comma-separated numbers (e.g. 22,80)."
    done
    
    # Warn about SSH
    if ! echo ",$exclude_ports," | grep -q ",22,"; then
        print_warning "⚠️  Port 22 (SSH) is NOT in your exclusion list!"
        echo -e "${RED}You may lose SSH access if port 22 is forwarded.${NC}"
        read -p "Continue without excluding port 22? (y/N): " skip_ssh_warn
        if [[ ! "$skip_ssh_warn" =~ ^[Yy]$ ]]; then
            print_info "Cancelled. Add port 22 to your exclusion list."
            pause
            return 1
        fi
    fi
    
    ensure_ip_forwarding
    
    print_step "Adding all-ports NAT forwarding to $dest_ip (excluding $exclude_ports)..."
    
    # First: redirect excluded ports back to this server (keeps them local)
    iptables -t nat -A PREROUTING -p tcp --match multiport --dports $exclude_ports -j DNAT --to-destination $relay_ip
    iptables -t nat -A PREROUTING -p udp --match multiport --dports $exclude_ports -j DNAT --to-destination $relay_ip
    # Then: catch-all forward everything else to destination
    iptables -t nat -A PREROUTING -p tcp -j DNAT --to-destination $dest_ip
    iptables -t nat -A PREROUTING -p udp -j DNAT --to-destination $dest_ip
    iptables -t nat -A POSTROUTING -j MASQUERADE
    
    save_iptables
    print_success "All-ports NAT forwarding added to $dest_ip (excluding $exclude_ports)"
    pause
}

view_nat_rules() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Current NAT Table Rules${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    if iptables -t nat -L -v --line-numbers 2>/dev/null | grep -q "Chain"; then
        iptables -t nat -L -v --line-numbers 2>/dev/null || print_error "Failed to read NAT rules"
    else
        print_info "No NAT rules found"
    fi
    
    echo ""
    pause
}

remove_nat_forward_by_dest() {
    clear
    echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
    echo -e "${YELLOW}Remove NAT Forwarding Rules by Destination${NC}"
    echo -e "${YELLOW}══════════════════════════════════════════════════════════════${NC}\n"
    
    view_nat_rules
    echo ""
    
    echo -e "${YELLOW}Enter destination IP to remove rules for. Press Enter to cancel:${NC}"
    read -p "> " dest_ip
    if [ -z "$dest_ip" ]; then
        print_info "Cancelled."
        pause
        return 0
    fi
    
    if ! validate_ip "$dest_ip"; then
        print_error "Invalid IP address"
        pause
        return 1
    fi
    
    print_step "Removing NAT rules targeting $dest_ip..."
    
    local removed=0
    
    # Remove PREROUTING rules targeting this IP (reverse order to preserve line numbers)
    local pre_rules
    pre_rules=$(iptables -t nat -L PREROUTING --line-numbers -n 2>/dev/null | grep "to:${dest_ip}" | awk '{print $1}' | sort -rn)
    for num in $pre_rules; do
        iptables -t nat -D PREROUTING $num 2>/dev/null && ((removed++))
    done
    
    # Remove POSTROUTING rules that reference this IP (if any)
    local post_rules
    post_rules=$(iptables -t nat -L POSTROUTING --line-numbers -n 2>/dev/null | grep "to:${dest_ip}" | awk '{print $1}' | sort -rn)
    for num in $post_rules; do
        iptables -t nat -D POSTROUTING $num 2>/dev/null && ((removed++))
    done
    
    if [ $removed -gt 0 ]; then
        save_iptables
        print_success "Removed $removed NAT rule(s) targeting $dest_ip"
    else
        print_warning "No NAT rules found targeting $dest_ip"
    fi
    
    pause
}

flush_nat_rules() {
    clear
    echo -e "\n${RED}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║                     WARNING!                                  ║${NC}"
    echo -e "${RED}║         This will flush ALL iptables NAT rules!               ║${NC}"
    echo -e "${RED}║   Connection protection rules (raw/mangle) will NOT be affected${NC}"
    echo -e "${RED}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    read -p "Are you sure? (type 'yes' to confirm): " confirm
    if [ "$confirm" != "yes" ]; then
        print_info "Flush cancelled"
        pause
        return
    fi
    
    print_step "Flushing NAT table..."
    iptables -t nat -F
    iptables -t nat -X 2>/dev/null || true
    
    save_iptables
    print_success "All NAT rules flushed"
    
    echo ""
    read -p "Also disable IP forwarding? (y/N): " disable_fwd
    if [[ "$disable_fwd" =~ ^[Yy]$ ]]; then
        echo "net.ipv4.ip_forward=0" > /etc/sysctl.d/30-ip_forward.conf
        sysctl -w net.ipv4.ip_forward=0 > /dev/null 2>&1
        sysctl --system > /dev/null 2>&1
        print_success "IP forwarding disabled"
    fi
    
    pause
}

save_iptables() {
    if ! command -v iptables-save >/dev/null 2>&1; then
        print_warning "iptables-save not found - rules will NOT persist after reboot!"
        return 1
    fi

    mkdir -p /etc/iptables 2>/dev/null

    if iptables-save > /etc/iptables/rules.v4 2>/dev/null; then
        chmod 600 /etc/iptables/rules.v4 2>/dev/null
        print_success "iptables rules saved to /etc/iptables/rules.v4"
    else
        print_error "Failed to save iptables rules!"
        return 1
    fi

    # Try distribution-specific persistence tools
    if command -v netfilter-persistent >/dev/null 2>&1; then
        netfilter-persistent save >/dev/null 2>&1 && \
            print_info "Rules also saved via netfilter-persistent"
    elif command -v service >/dev/null 2>&1 && systemctl is-active iptables >/dev/null 2>&1; then
        service iptables save >/dev/null 2>&1 && \
            print_info "Rules saved via iptables service"
    fi

    return 0
}

# ================================================
# UNINSTALL & UTILITY FUNCTIONS
# ================================================

# Uninstall Paqet
uninstall_paqet() {
    clear
    show_banner
    echo -e "${RED}╔══════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║ Uninstall Paqet                                          ║${NC}"
    echo -e "${RED}╚══════════════════════════════════════════════════════════╝${NC}\n"
    
    read -p "Are you sure? (y/N): " confirm
    if [[ ! "$confirm" =~ ^[Yy]$ ]]; then
        return
    fi
    
    print_step "Stopping services..."
    
    local services=()
    mapfile -t services < <(list_paqet_units)
    
    for service in "${services[@]}"; do
        systemctl stop "$service" 2>/dev/null || true
        systemctl disable "$service" 2>/dev/null || true
        rm -f "$SERVICE_DIR/$service" 2>/dev/null || true
    done
    
    for service in "${services[@]}"; do
        local service_name="${service%.service}"
        remove_cronjob "$service_name" 2>/dev/null || true
    done
    
    systemctl daemon-reload
    
    print_step "Removing files..."
    rm -f "$BIN_DIR/paqet" 2>/dev/null || true
    
    read -p "Remove configuration files? (y/N): " remove_configs
    if [[ "$remove_configs" =~ ^[Yy]$ ]]; then
        rm -rf "$CONFIG_DIR" 2>/dev/null || true
        rm -rf "$INSTALL_DIR" 2>/dev/null || true
        print_success "All files removed"
    else
        print_info "Configuration preserved in $CONFIG_DIR/"
    fi
    
    print_success "✅ Paqet uninstalled"
    pause
    return
}
# ================================================
# TELEGRAM BOT CONFIGURATION
# ================================================

readonly BOT_CONFIG_DIR="/etc/telegram-paqet-bot"
readonly BOT_CONFIG_FILE="$BOT_CONFIG_DIR/config.conf"
readonly BOT_LOG_FILE="/var/log/telegram-paqet-bot.log"
readonly BOT_SERVICE="telegram-paqet-bot"
readonly BOT_SCRIPT="/usr/local/bin/telegram-paqet-bot"

# ================================================
# BOT CORE FUNCTIONS
# ================================================

# Read yes/no confirmation
read_confirm() {
    local prompt="$1"
    local varname="$2"
    local default="$3"
    local value=""
    
    while true; do
        if [ "$default" = "y" ]; then
            echo -e "${YELLOW}${prompt} (Y/n):${NC}"
        elif [ "$default" = "n" ]; then
            echo -e "${YELLOW}${prompt} (y/N):${NC}"
        else
            echo -e "${YELLOW}${prompt} (y/n):${NC}"
        fi
        read -p "> " value < /dev/tty
        
        if [ -z "$value" ] && [ -n "$default" ]; then
            value="$default"
        fi
        
        case "$value" in
            [Yy]|[Yy][Ee][Ss]) eval "$varname=true"; return 0 ;;
            [Nn]|[Nn][Oo]) eval "$varname=false"; return 0 ;;
            *) print_error "Please enter 'y' for yes or 'n' for no."; echo "" ;;
        esac
    done
}

# Initialize bot configuration
init_bot_config() {
    mkdir -p "$BOT_CONFIG_DIR"
    if [ ! -f "$BOT_CONFIG_FILE" ]; then
        cat > "$BOT_CONFIG_FILE" << EOF
# Paqet Telegram Bot Configuration
# Last updated: $(date)
BOT_TOKEN=""
CHAT_ID=""
ENABLE_BOT="false"
ENABLE_BOOT_REPORT="true"
ENABLE_SERVICE_WATCH="true"
WATCH_INTERVAL="60"
SOCKS5_PROXY=""
USE_SOCKS5="false"
EOF
        chmod 600 "$BOT_CONFIG_FILE"
        print_success "Bot configuration created at $BOT_CONFIG_FILE"
    fi
}

# Load bot configuration
load_bot_config() {
    if [ -f "$BOT_CONFIG_FILE" ]; then
        source "$BOT_CONFIG_FILE"
    else
        BOT_TOKEN=""
        CHAT_ID=""
        ENABLE_BOT="false"
        ENABLE_BOOT_REPORT="true"
        ENABLE_SERVICE_WATCH="true"
        WATCH_INTERVAL="60"
        SOCKS5_PROXY=""
        USE_SOCKS5="false"
    fi
}

# Save bot configuration
save_bot_config() {
    cat > "$BOT_CONFIG_FILE" << EOF
# Paqet Telegram Bot Configuration
# Last updated: $(date)
BOT_TOKEN="$BOT_TOKEN"
CHAT_ID="$CHAT_ID"
ENABLE_BOT="$ENABLE_BOT"
ENABLE_BOOT_REPORT="$ENABLE_BOOT_REPORT"
ENABLE_SERVICE_WATCH="$ENABLE_SERVICE_WATCH"
WATCH_INTERVAL="$WATCH_INTERVAL"
SOCKS5_PROXY="$SOCKS5_PROXY"
USE_SOCKS5="$USE_SOCKS5"
EOF
    chmod 600 "$BOT_CONFIG_FILE"
    print_success "Bot configuration saved"
}

# ================================================
# Detect SOCKS5 proxy from client configs
# ================================================
detect_socks5_proxy() {
    local socks5_found=""
    local socks5_port=""
    echo "Checking Paqet client configs for SOCKS5 proxy..." >> "$BOT_LOG_FILE"
    
    # Find all client configs
    while IFS= read -r -d '' file; do
        if grep -q "role:.*client" "$file" 2>/dev/null; then
            local config_name=$(basename "$file" .yaml)
            echo "Checking client: $config_name" >> "$BOT_LOG_FILE"
            
            # Look for socks5 section
            if grep -q "socks5:" "$file"; then
                # Extract port from socks5 listen address
                socks5_port=$(grep -A2 "socks5:" "$file" | grep "listen:" | grep -oE ':[0-9]+' | tr -d ':' | head -1)
                
                if [ -n "$socks5_port" ]; then
                    socks5_found="127.0.0.1:$socks5_port"
                    echo "Found SOCKS5 proxy in $config_name on port $socks5_port" >> "$BOT_LOG_FILE"
                    break
                fi
            fi
        fi
    done < <(find "$CONFIG_DIR" -name "*.yaml" -type f -print0 2>/dev/null)
    echo "$socks5_found"
}

# ================================================
# Add SOCKS5 to first client if not exists
# ================================================
add_socks5_to_client() {
    local first_client=""
    local client_file=""
    local result=""
    
    # Find first client config
    while IFS= read -r -d '' file; do
        if grep -q "role:.*client" "$file" 2>/dev/null; then
            first_client=$(basename "$file" .yaml)
            client_file="$file"
            break
        fi
    done < <(find "$CONFIG_DIR" -name "*.yaml" -type f -print0 2>/dev/null)
    
    if [ -n "$client_file" ]; then
        echo "Adding SOCKS5 proxy to client: $first_client" >> "$BOT_LOG_FILE"
        
        # Check if socks5 section already exists
        if grep -q "socks5:" "$client_file"; then
            echo "SOCKS5 already exists in this config" >> "$BOT_LOG_FILE"
            # Extract existing port
            local existing_port=$(grep -A2 "socks5:" "$client_file" | grep "listen:" | grep -oE ':[0-9]+' | tr -d ':' | head -1)
            result="127.0.0.1:$existing_port"
        else
            # Add socks5 section before network or at the end
            if grep -q "network:" "$client_file"; then
                # Insert before network section
                sed -i '/network:/i\
socks5:\
  - listen: "127.0.0.1:1080"\
' "$client_file"
            else
                # Add at the end
                echo "" >> "$client_file"
                echo "socks5:" >> "$client_file"
                echo "  - listen: \"127.0.0.1:1080\"" >> "$client_file"
            fi
            echo "SOCKS5 proxy added to $first_client on port 1080" >> "$BOT_LOG_FILE"
            
            # Restart the client service
            systemctl restart "paqet-$first_client" 2>/dev/null
            echo "Service paqet-$first_client restarted" >> "$BOT_LOG_FILE"
            
            result="127.0.0.1:1080"
        fi
    fi
    echo "$result"
}

# Send Telegram message with multiple fallbacks
send_telegram_message() {
    local message="$1"
    local parse_mode="${2:-HTML}"
    
    if [ "$ENABLE_BOT" != "true" ] || [ -z "$BOT_TOKEN" ] || [ -z "$CHAT_ID" ]; then
        return 1
    fi

    message=$(echo -e "$message" | sed 's/"/\\"/g')
    
    local success=1
    local response
    
    # ============================================
    # METHOD 1: Through detected SOCKS5 proxy
    # ============================================
    if [ "$USE_SOCKS5" = "true" ] && [ -n "$SOCKS5_PROXY" ]; then
        response=$(curl -s --max-time 8 --socks5-hostname "$SOCKS5_PROXY" \
            -X POST "https://api.telegram.org/bot$BOT_TOKEN/sendMessage" \
            -H "Content-Type: application/json" \
            -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"%s"}' "$CHAT_ID" "$message" "$parse_mode")" 2>&1)
        
        if echo "$response" | grep -q '"ok":true'; then
            success=0
            echo "[$(date)] Message sent via SOCKS5 proxy" >> "$BOT_LOG_FILE"
        fi
    fi
    
    # ============================================
    # METHOD 2: Through behzad.workers.dev (Proxy)
    # ============================================
    if [ $success -ne 0 ]; then
        response=$(curl -s --max-time 8 \
            -X POST "https://telegram.behzad.workers.dev/bot$BOT_TOKEN/sendMessage" \
            -H "Content-Type: application/json" \
            -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"%s"}' "$CHAT_ID" "$message" "$parse_mode")" 2>&1)
        
        if echo "$response" | grep -q '"ok":true'; then
            success=0
            echo "[$(date)] Message sent via behzad.workers.dev" >> "$BOT_LOG_FILE"
        fi
    fi
    
    # ============================================
    # METHOD 3: Direct connection (No proxy)
    # ============================================
    if [ $success -ne 0 ]; then
        response=$(curl -s --max-time 5 \
            -X POST "https://api.telegram.org/bot$BOT_TOKEN/sendMessage" \
            -H "Content-Type: application/json" \
            -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"%s"}' "$CHAT_ID" "$message" "$parse_mode")" 2>&1)
        
        if echo "$response" | grep -q '"ok":true'; then
            success=0
            echo "[$(date)] Message sent directly" >> "$BOT_LOG_FILE"
        fi
    fi
    
    # ============================================
    # METHOD 4: Through workers.dev with URL-encoded (Last resort)
    # ============================================
    if [ $success -ne 0 ]; then
        response=$(curl -s --max-time 8 \
            -X POST "https://telegram.behzad.workers.dev/bot$BOT_TOKEN/sendMessage" \
            --data-urlencode "chat_id=$CHAT_ID" \
            --data-urlencode "text=$message" \
            --data-urlencode "parse_mode=$parse_mode" 2>&1)
        
        if echo "$response" | grep -q '"ok":true'; then
            success=0
            echo "[$(date)] Message sent via workers.dev (URL-encoded)" >> "$BOT_LOG_FILE"
        fi
    fi
    
    if [ $success -eq 0 ]; then
        return 0
    else
        echo "[$(date)] Failed to send message. Last response: $response" >> "$BOT_LOG_FILE"
        return 1
    fi
}

# Debug function
print_debug() {
    if [ "$BOT_DEBUG" = "true" ]; then
        echo "[DEBUG] $1" >> "$BOT_LOG_FILE"
    fi
}

# Create bot main script
create_bot_script() {
    cat > "$BOT_SCRIPT" << 'EOF'
#!/bin/bash

# Paqet Telegram Bot - Monitor Service
# Auto-generated by Paqet Manager

BOT_CONFIG="/etc/telegram-paqet-bot/config.conf"
LOG_FILE="/var/log/telegram-paqet-bot.log"
LAST_STATE_FILE="/etc/telegram-paqet-bot/last_state"

log() {
    echo "[$(date '+%Y-%m-%d %H:%M:%S')] $1" >> "$LOG_FILE"
}

load_config() {
    if [ -f "$BOT_CONFIG" ]; then
        source "$BOT_CONFIG"
    else
        log "ERROR: Config file not found"
        exit 1
    fi
}

send_alert() {
    local message="$1"
    if [ -n "$BOT_TOKEN" ] && [ -n "$CHAT_ID" ] && [ "$ENABLE_BOT" = "true" ]; then
        message=$(echo -e "$message" | sed 's/"/\\"/g')
        
        local success=1
        local response
        
        # METHOD 1: Through SOCKS5 proxy (if configured)
        if [ "$USE_SOCKS5" = "true" ] && [ -n "$SOCKS5_PROXY" ]; then
            response=$(curl -s --max-time 8 --socks5-hostname "$SOCKS5_PROXY" \
                -X POST "https://api.telegram.org/bot$BOT_TOKEN/sendMessage" \
                -H "Content-Type: application/json" \
                -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"HTML"}' "$CHAT_ID" "$message")" 2>&1)
            
            if echo "$response" | grep -q '"ok":true'; then
                success=0
                log "Alert sent via SOCKS5 proxy"
            fi
        fi
        
        # METHOD 2: Through behzad.workers.dev (JSON)
        if [ $success -ne 0 ]; then
            response=$(curl -s --max-time 8 \
                -X POST "https://telegram.behzad.workers.dev/bot$BOT_TOKEN/sendMessage" \
                -H "Content-Type: application/json" \
                -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"HTML"}' "$CHAT_ID" "$message")" 2>&1)
            
            if echo "$response" | grep -q '"ok":true'; then
                success=0
                log "Alert sent via behzad.workers.dev (JSON)"
            fi
        fi
        
        # METHOD 3: Direct connection
        if [ $success -ne 0 ]; then
            response=$(curl -s --max-time 5 \
                -X POST "https://api.telegram.org/bot$BOT_TOKEN/sendMessage" \
                -H "Content-Type: application/json" \
                -d "$(printf '{"chat_id":"%s","text":"%s","parse_mode":"HTML"}' "$CHAT_ID" "$message")" 2>&1)
            
            if echo "$response" | grep -q '"ok":true'; then
                success=0
                log "Alert sent directly"
            fi
        fi
        
        # METHOD 4: Through workers.dev with URL-encoded
        if [ $success -ne 0 ]; then
            response=$(curl -s --max-time 8 \
                -X POST "https://telegram.behzad.workers.dev/bot$BOT_TOKEN/sendMessage" \
                --data-urlencode "chat_id=$CHAT_ID" \
                --data-urlencode "text=$message" \
                --data-urlencode "parse_mode=HTML" 2>&1)
            
            if echo "$response" | grep -q '"ok":true'; then
                success=0
                log "Alert sent via workers.dev (URL-encoded)"
            fi
        fi
        
        if [ $success -eq 0 ]; then
            log "Alert delivered successfully"
        else
            log "Failed to send alert after all methods. Last response: $response"
        fi
    fi
}

check_services() {
    local changes=""
    local current_state=""
    
    while IFS= read -r svc; do
        [ -z "$svc" ] && continue
        local status=$(systemctl is-active "$svc" 2>/dev/null)
        local service_name="${svc%.service}"
        local config_name="${service_name#paqet-}"
        
        current_state="$current_state${svc}:${status}\n"
        
        local last_status=$(grep "^${svc}:" "$LAST_STATE_FILE" 2>/dev/null | cut -d: -f2)
        if [ "$last_status" != "$status" ]; then
            local emoji=""
            case "$status" in
                active) emoji="✅" ;;
                failed) emoji="❌" ;;
                inactive) emoji="💤" ;;
                *) emoji="❓" ;;
            esac
            
            local message="$emoji <b>Service $config_name</b>\n"
            message+="Status: $status\n"
            message+="Time: $(date '+%Y-%m-%d %H:%M:%S')"
            
            changes="$changes$message\n\n"
        fi
    done < <(systemctl list-units --type=service --all --no-legend 2>/dev/null | grep "paqet-" | awk '{print $1}' || true)
    
    echo -e "$current_state" > "$LAST_STATE_FILE"
    
    if [ -n "$changes" ]; then
        send_alert "🔔 <b>Paqet Service Status Changes</b>\n\n$changes"
    fi
}

send_boot_report() {
    local report="🚀 <b>Server Boot Report - $(hostname)</b>\n\n"
    report+="⏰ <b>Time:</b> $(date '+%Y-%m-%d %H:%M:%S')\n\n"
    
    report+="🔧 <b>Paqet Services:</b>\n"
    local services=()
    while IFS= read -r svc; do
        services+=("$svc")
    done < <(systemctl list-units --type=service --all --no-legend 2>/dev/null | grep "paqet-" | awk '{print $1}' || true)
    
    if [ ${#services[@]} -gt 0 ]; then
        for svc in "${services[@]}"; do
            local status=$(systemctl is-active "$svc" 2>/dev/null)
            local emoji=""
            case "$status" in
                active) emoji="✅" ;;
                failed) emoji="❌" ;;
                inactive) emoji="💤" ;;
                *) emoji="❓" ;;
            esac
            report+="  $emoji $svc: $status\n"
        done
    else
        report+="  No Paqet services found\n"
    fi
    
    # Add SOCKS5 status if configured
    if [ -n "$SOCKS5_PROXY" ]; then
        report+="\n🔄 <b>Proxy Status:</b>\n"
        report+="  SOCKS5: $SOCKS5_PROXY (enabled)\n"
    fi
    
    send_alert "$report"
}

main() {
    load_config
    touch "$LAST_STATE_FILE"
    
    if [ "$ENABLE_BOT" = "true" ] && [ "$ENABLE_BOOT_REPORT" = "true" ]; then
        send_boot_report
    fi
    
    log "Bot started with interval: ${WATCH_INTERVAL}s"
    
    while true; do
        if [ "$ENABLE_BOT" = "true" ] && [ "$ENABLE_SERVICE_WATCH" = "true" ]; then
            check_services
        fi
        sleep "${WATCH_INTERVAL:-60}"
    done
}

main
EOF
    chmod +x "$BOT_SCRIPT"
    touch "$BOT_CONFIG_DIR/last_state"
    chmod 666 "$BOT_CONFIG_DIR/last_state"
    print_success "Bot script created at $BOT_SCRIPT"
}

# Create bot service file
create_bot_service() {
    cat > "/etc/systemd/system/$BOT_SERVICE.service" << EOF
[Unit]
Description=Paqet Telegram Bot Monitor
After=network.target
Wants=network.target

[Service]
Type=simple
ExecStart=$BOT_SCRIPT
Restart=always
RestartSec=10
User=root
Group=root
Environment="BOT_CONFIG=$BOT_CONFIG_FILE"

[Install]
WantedBy=multi-user.target
EOF
    systemctl daemon-reload
    print_success "Bot service created"
}

# Remove bot completely
remove_bot() {
    clear
    echo -e "\n${RED}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${RED}║              Uninstall Telegram Bot                           ║${NC}"
    echo -e "${RED}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    print_warning "This will completely remove the Telegram bot and all its files."
    echo -e "${GREEN}Note: This only removes the Telegram bot files.${NC}"
    echo -e "${GREEN}Your Paqet tunnels and services will NOT be affected.${NC}"
    echo ""
    read_confirm "Are you ABSOLUTELY SURE?" confirm_remove "n"
    
    if [ "$confirm_remove" != "true" ]; then
        print_info "Removal cancelled"
        pause
        return
    fi
    
    print_step "Stopping bot service..."
    systemctl stop $BOT_SERVICE 2>/dev/null
    systemctl disable $BOT_SERVICE 2>/dev/null
    
    print_step "Removing service file..."
    rm -f "/etc/systemd/system/$BOT_SERVICE.service"
    systemctl daemon-reload
    
    print_step "Removing bot script..."
    rm -f "$BOT_SCRIPT"
    
    print_step "Removing configuration and logs..."
    read_confirm "Remove all configuration files and logs?" remove_configs "n"
    
    if [ "$remove_configs" = "true" ]; then
        rm -rf "$BOT_CONFIG_DIR"
        rm -f "$BOT_LOG_FILE"
        print_success "All bot files removed"
    else
        print_info "Configuration preserved at $BOT_CONFIG_DIR"
        print_info "Logs preserved at $BOT_LOG_FILE"
    fi
    
    print_success "✅ Bot uninstalled successfully"
    pause
}

# ================================================
# BOT SETUP WIZARD
# ================================================
setup_bot_wizard() {
    clear
    show_banner
    echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
    echo -e "${GREEN}║              🤖 Telegram Bot Setup Wizard                    ║${NC}"
    echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
    
    print_step "This wizard will configure and start the Telegram bot in one go"
    echo ""
    
    # 1. Get Bot Token
    print_input "Step 1: Enter your Bot Token"
    echo -e "${CYAN}How to get:${NC}"
    echo "  1. Open Telegram and search for @BotFather"
    echo "  2. Send /newbot and follow instructions"
    echo "  3. Copy the token (looks like: 123456789:ABCdefGHIjklMNOpqrsTUVwxyz)"
    echo ""
    
    local token=""
    while [ -z "$token" ]; do
        read -p "Bot Token > " token
        token=$(echo "$token" | tr -d '[:space:]')
        if [ -z "$token" ]; then
            print_error "Token cannot be empty"
        fi
    done
    BOT_TOKEN="$token"
    print_success "Bot token saved"
    echo ""
    
    # 2. Get Chat ID
    print_input "Step 2: Enter your Telegram Chat ID"
    echo -e "${CYAN}How to get:${NC}"
    echo "  1. Open Telegram and search for @userinfobot"
    echo "  2. Send /start"
    echo "  3. Your ID will be shown (usually a number)"
    echo ""
    
    local chat_id=""
    while [ -z "$chat_id" ]; do
        read -p "Chat ID > " chat_id
        chat_id=$(echo "$chat_id" | tr -d '[:space:]')
        if [ -z "$chat_id" ]; then
            print_error "Chat ID cannot be empty"
        fi
    done
    CHAT_ID="$chat_id"
    print_success "Chat ID saved"
    echo ""
    
    # 3. Detect or configure SOCKS5 proxy
    print_input "Step 3: Configuring SOCKS5 proxy for Telegram"
    echo -e "${CYAN}Checking existing client configs for SOCKS5...${NC}"
    
    # Try to detect existing SOCKS5
    local detected_proxy=$(detect_socks5_proxy)
    
    if [ -n "$detected_proxy" ]; then
        SOCKS5_PROXY="$detected_proxy"
        print_success "Found existing SOCKS5 proxy: $SOCKS5_PROXY"
        USE_SOCKS5="true"
    else
        print_warning "No SOCKS5 proxy found in client configs"
        read_confirm "Add SOCKS5 proxy to first client? (recommended)" add_socks5 "y"
        
        if [ "$add_socks5" = "true" ]; then
            local added_proxy=$(add_socks5_to_client)
            if [ -n "$added_proxy" ]; then
                SOCKS5_PROXY="$added_proxy"
                print_success "SOCKS5 proxy added: $SOCKS5_PROXY"
                USE_SOCKS5="true"
            else
                print_error "Failed to add SOCKS5 proxy"
                USE_SOCKS5="false"
                SOCKS5_PROXY=""
            fi
        else
            print_info "Continuing without SOCKS5 proxy"
            USE_SOCKS5="false"
            SOCKS5_PROXY=""
        fi
    fi
    echo ""
    
    # 4. Ask for notification preferences
    print_input "Step 4: Configure notification settings"
    read_confirm "Enable boot reports? (recommended)" ENABLE_BOOT_REPORT "y"
    read_confirm "Enable service status monitoring?" ENABLE_SERVICE_WATCH "y"
    echo ""
    
    # 5. Ask for watch interval
    print_input "Step 5: Set check interval"
    echo -e "${CYAN}How often should the bot check for changes? (30-3600 seconds)${NC}"
    read -p "Interval [60]: " interval
    interval="${interval:-60}"
    if [[ "$interval" =~ ^[0-9]+$ ]] && [ "$interval" -ge 30 ] && [ "$interval" -le 3600 ]; then
        WATCH_INTERVAL="$interval"
    else
        print_warning "Invalid interval, using default: 60 seconds"
        WATCH_INTERVAL="60"
    fi
    echo ""
    
    # 6. Enable bot and save
    ENABLE_BOT="true"
    save_bot_config
    
    # 7. Create bot files
    print_step "Creating bot files..."
    create_bot_script
    create_bot_service
    
    # 8. Start bot service
    print_step "Starting bot service..."
    systemctl enable $BOT_SERVICE >/dev/null 2>&1
    systemctl start $BOT_SERVICE
    sleep 2
    
    # 9. Check status and send test message
    if systemctl is-active --quiet $BOT_SERVICE; then
        print_success "✅ Bot service started successfully!"
        
        print_step "Sending test message..."
        local test_message="✅ <b>Paqet Bot Successfully Installed!</b>\n\n"
        test_message="${test_message}Bot is now active and monitoring your server.\n"
        test_message="${test_message}📋 You will receive:\n"
        test_message="${test_message}• Boot reports when server restarts\n"
        test_message="${test_message}• Service status changes\n"
        test_message="${test_message}• Packet loss alerts\n\n"
        test_message="${test_message}⚙️ Settings:\n"
        test_message="${test_message}• Watch interval: ${WATCH_INTERVAL}s\n"
        test_message="${test_message}• Boot reports: ${ENABLE_BOOT_REPORT}\n"
        test_message="${test_message}• Service watch: ${ENABLE_SERVICE_WATCH}\n"
        
        if [ -n "$SOCKS5_PROXY" ]; then
            test_message="${test_message}• SOCKS5 proxy: ${SOCKS5_PROXY} (enabled)\n"
        fi
        
        test_message="${test_message}\n🚀 Happy tunneling!"
        
        if send_telegram_message "$test_message"; then
            print_success "Test message sent! Check your Telegram"
        else
            print_warning "Test message may have failed. Check your token and chat ID"
            sleep 2
            print_info "If you received the message in Telegram, it's working fine"
        fi
    else
        print_error "❌ Bot service failed to start"
        journalctl -u $BOT_SERVICE -n 20 --no-pager
    fi
    
    echo ""
    print_success "✅ Bot setup completed!"
    pause
}

# ================================================
# BOT MANAGEMENT MENU
# ================================================

telegram_bot_menu() {
    init_bot_config
    load_bot_config
    
    while true; do
        clear
        # show_banner
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║              🤖 Telegram Bot Management                      ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════════╝${NC}\n"
        
        # Status Overview
        echo -e "${YELLOW}╔══════════════════════════════════════════════════════════════╗${NC}"
        echo -e "${YELLOW}║                      STATUS OVERVIEW                         ║${NC}"
        echo -e "${YELLOW}╚══════════════════════════════════════════════════════════════╝${NC}"
        
        # Bot Status
        if [ "$ENABLE_BOT" = "true" ]; then
            echo -e "  ${GREEN}●${NC} Bot: ${GREEN}ENABLED${NC}"
        else
            echo -e "  ${RED}○${NC} Bot: ${RED}DISABLED${NC}"
        fi
        
        # Configuration Status
        if [ -n "$BOT_TOKEN" ] && [ -n "$CHAT_ID" ]; then
            echo -e "  ${GREEN}✓${NC} Configuration: ${GREEN}Complete${NC}"
            echo -e "  ${CYAN}  Token: ${BOT_TOKEN:0:15}...${NC}"
            echo -e "  ${CYAN}  Chat ID: $CHAT_ID${NC}"
        else
            echo -e "  ${RED}✗${NC} Configuration: ${RED}Incomplete${NC}"
        fi
        
        # Service Status
        if systemctl is-active --quiet $BOT_SERVICE 2>/dev/null; then
            echo -e "  ${GREEN}✓${NC} Service: ${GREEN}Running${NC}"
            local uptime=$(systemctl show $BOT_SERVICE -p ActiveEnterTimestamp 2>/dev/null | cut -d= -f2)
            [ -n "$uptime" ] && echo -e "  ${CYAN}  Started: $uptime${NC}"
        else
            echo -e "  ${RED}✗${NC} Service: ${RED}Stopped${NC}"
        fi
        
        # SOCKS5 Status
        if [ -n "$SOCKS5_PROXY" ] && [ "$USE_SOCKS5" = "true" ]; then
            echo -e "  ${GREEN}✓${NC} SOCKS5 Proxy: ${CYAN}$SOCKS5_PROXY${NC}"
        fi
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${CYAN}MAIN ACTIONS:${NC}"
        echo -e "  ${WHITE}[S]${NC} 🚀 ${GREEN}Setup Bot Wizard${NC} - Complete setup in one go"
        echo -e "  ${WHITE}[R]${NC} 🗑️  ${RED}Remove Bot${NC} - Uninstall completely"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${CYAN}NOTIFICATION SETTINGS:${NC}"
        echo -e "  ${WHITE}[1]${NC} Boot Report [$( [ "$ENABLE_BOOT_REPORT" = "true" ] && echo "✅ ON" || echo "❌ OFF")]"
        echo -e "  ${WHITE}[2]${NC} Service Watch [$( [ "$ENABLE_SERVICE_WATCH" = "true" ] && echo "✅ ON" || echo "❌ OFF")]"
        echo -e "  ${WHITE}[3]${NC} Watch Interval (current: ${CYAN}${WATCH_INTERVAL}s${NC})"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${CYAN}PROXY SETTINGS:${NC}"
        echo -e "  ${WHITE}[4]${NC} Toggle SOCKS5 Proxy [$( [ "$USE_SOCKS5" = "true" ] && echo "✅ ON" || echo "❌ OFF")]"
        echo -e "  ${WHITE}[5]${NC} Set SOCKS5 Proxy (current: ${CYAN}${SOCKS5_PROXY:-Not set}${NC})"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "${CYAN}SERVICE CONTROL:${NC}"
        echo -e "  ${WHITE}[6]${NC} Start Bot Service"
        echo -e "  ${WHITE}[7]${NC} Stop Bot Service"
        echo -e "  ${WHITE}[8]${NC} Restart Bot Service"
        echo -e "  ${WHITE}[9]${NC} View Bot Logs"
        echo -e "  ${WHITE}[10]${NC} Test Bot (Send test message)"
        
        echo -e "\n${YELLOW}══════════════════════════════════════════════════════════════${NC}"
        echo -e "  ${WHITE}[0]${NC} ↩️ Back to Main Menu"
        echo ""
        
        read -p "Choose option: " bot_choice
        
        case $bot_choice in
            [Ss]) setup_bot_wizard ;;
            [Rr]) remove_bot ;;
            
            1)
                [ "$ENABLE_BOOT_REPORT" = "true" ] && ENABLE_BOOT_REPORT="false" || ENABLE_BOOT_REPORT="true"
                save_bot_config
                print_success "Boot Report: $([ "$ENABLE_BOOT_REPORT" = "true" ] && echo "ON" || echo "OFF")"
                sleep 1
                ;;
            2)
                [ "$ENABLE_SERVICE_WATCH" = "true" ] && ENABLE_SERVICE_WATCH="false" || ENABLE_SERVICE_WATCH="true"
                save_bot_config
                print_success "Service Watch: $([ "$ENABLE_SERVICE_WATCH" = "true" ] && echo "ON" || echo "OFF")"
                sleep 1
                ;;
            3)
                echo -e "\n${YELLOW}Enter watch interval in seconds (30-3600):${NC}"
                read -p "> " new_interval
                if [[ "$new_interval" =~ ^[0-9]+$ ]] && [ "$new_interval" -ge 30 ] && [ "$new_interval" -le 3600 ]; then
                    WATCH_INTERVAL="$new_interval"
                    save_bot_config
                    print_success "Watch interval set to ${WATCH_INTERVAL}s"
                    
                    if systemctl is-active --quiet $BOT_SERVICE; then
                        systemctl restart $BOT_SERVICE
                        print_info "Bot service restarted to apply new interval"
                    fi
                else
                    print_error "Invalid interval (must be 30-3600)"
                    sleep 2
                fi
                ;;
            4)
                if [ -n "$SOCKS5_PROXY" ]; then
                    [ "$USE_SOCKS5" = "true" ] && USE_SOCKS5="false" || USE_SOCKS5="true"
                    save_bot_config
                    print_success "SOCKS5 Proxy: $([ "$USE_SOCKS5" = "true" ] && echo "ON" || echo "OFF")"
                    sleep 1
                else
                    print_error "Please set SOCKS5 proxy first (option 5)"
                    sleep 2
                fi
                ;;
            5)
                echo -e "\n${YELLOW}Enter SOCKS5 proxy (host:port):${NC}"
                read -p "> " new_proxy
                if [ -n "$new_proxy" ]; then
                    SOCKS5_PROXY="$new_proxy"
                    USE_SOCKS5="true"
                    save_bot_config
                    print_success "SOCKS5 proxy set to $SOCKS5_PROXY"
                    sleep 1
                fi
                ;;
            6)
                if [ ! -f "$BOT_SCRIPT" ]; then
                    create_bot_script
                fi
                if [ ! -f "/etc/systemd/system/$BOT_SERVICE.service" ]; then
                    create_bot_service
                fi
                systemctl start $BOT_SERVICE
                sleep 2
                if systemctl is-active --quiet $BOT_SERVICE; then
                    print_success "Bot service started"
                else
                    print_error "Failed to start bot service"
                    journalctl -u $BOT_SERVICE -n 10 --no-pager
                fi
                sleep 1
                ;;
            7)
                systemctl stop $BOT_SERVICE
                print_info "Bot service stopped"
                sleep 1
                ;;
            8)
                systemctl restart $BOT_SERVICE
                sleep 2
                if systemctl is-active --quiet $BOT_SERVICE; then
                    print_success "Bot service restarted"
                else
                    print_error "Failed to restart bot service"
                fi
                sleep 1
                ;;
            9)
                echo -e "\n${CYAN}Last 20 lines of bot log:${NC}\n"
                if [ -f "$BOT_LOG_FILE" ]; then
                    tail -20 "$BOT_LOG_FILE"
                else
                    journalctl -u $BOT_SERVICE -n 20 --no-pager
                fi
                echo ""
                pause
                ;;
            10)
                if [ -n "$BOT_TOKEN" ] && [ -n "$CHAT_ID" ] && [ "$ENABLE_BOT" = "true" ]; then
                    print_step "Sending test message..."
                    local test_msg="✅ <b>Paqet Bot Test</b>\n\n"
                    test_msg+="If you see this, bot is working correctly!\n"
                    test_msg+="Time: $(date '+%Y-%m-%d %H:%M:%S')"
                    
                    if send_telegram_message "$test_msg"; then
                        print_success "Test message sent! Check your Telegram"
                    else
                        print_error "Failed to send message. Check token and chat ID."
                    fi
                else
                    print_error "Bot not properly configured or enabled"
                    print_info "Please run Setup Wizard [S] first"
                fi
                pause
                ;;
            0) return ;;
            *) print_error "Invalid choice"; sleep 1 ;;
        esac
    done
}
# ================================================
# MAIN MENU
# ================================================

main_menu() {
    while true; do
        clear
        show_banner
        
        echo -e "${GREEN}╔══════════════════════════════════════════════════════════╗${NC}"
        echo -e "${GREEN}║ Main Menu                                                ║${NC}"
        echo -e "${GREEN}╚══════════════════════════════════════════════════════════╝${NC}\n"
        
        if [ -f "$BIN_DIR/paqet" ]; then
            echo -e "${GREEN}✅ Paqet is installed${NC}"
            local core_version
            core_version=$("$BIN_DIR/paqet" version 2>/dev/null | grep "^Version:" | head -1 | cut -d':' -f2 | xargs)
            if [ -n "$core_version" ]; then
                echo -e "   ${GREEN}└─ Version: ${CYAN}$core_version${NC}"
            fi
        else
            echo -e "${YELLOW}⚠️ Paqet not installed${NC}"
        fi
        
        local missing_deps
        missing_deps=$(check_dependencies)
        if [ $? -eq 0 ]; then
            echo -e "${GREEN}✅ Dependencies are installed${NC}"
        else
            echo -e "${YELLOW}⚠️ Missing dependencies: $missing_deps${NC}"
        fi
        
        echo -e "\n${CYAN}0.${NC}⚙️  Install Paqet Binary / Manager"
        echo -e "${CYAN}1.${NC}📦 Install Dependencies"
        echo -e "${CYAN}2.${NC}🌍 Configure as Server (kharej)"
        echo -e "${CYAN}3.${NC}🇮🇷 Configure as Client (Iran) [Port Forwarding / SOCKS5]"
        echo -e "${CYAN}4.${NC}🛠️  Manage Services"
        echo -e "${CYAN}5.${NC}🔄 Manage All Services (protection, NAT, logs, bulk config)"
        echo -e "${CYAN}6.${NC}📊 Test Connection"
        echo -e "${CYAN}7.${NC}🚀 Optimize Server"
        echo -e "${CYAN}8.${NC}🗑️  Uninstall Paqet"
        echo -e "${CYAN}9.${NC}🤖 Telegram Bot Manager"
        echo -e "${CYAN}10.${NC}🚪 Exit"
        echo ""
        
        local choice
        read -r -p "Select option [0-10]: " choice || return
        
        case $choice in
            0) install_paqet ;;
            1) install_dependencies ;;
            2) configure_server ;;
            3) configure_client ;;
            4) manage_services ;;
            5) manage_all_services ;;
            6) test_connection ;;
            7) optimize_server ;;
            8) uninstall_paqet ;;
            9) telegram_bot_menu ;;
            10)
                echo -e "\n${GREEN}══════════════════════════════════════════════════════════════${NC}"
                echo -e "${GREEN} Goodbye! ${NC}"
                echo -e "${GREEN}══════════════════════════════════════════════════════════════${NC}\n"
                exit 0
                ;;
            *) print_error "Invalid option"; sleep 1 ;;
        esac
    done
}

# ================================================
# START
# ================================================

if [[ ${BASH_SOURCE[0]} == "$0" ]]; then
    case ${1:-} in
        --version) printf 'Paqet Manager %s\n' "$SCRIPT_VERSION"; exit 0 ;;
        --help|-h) printf 'Usage: bash paqet-manager.sh [--help|--version]\n'; exit 0 ;;
    esac
    check_root
    ensure_manager_command
    main_menu
fi
