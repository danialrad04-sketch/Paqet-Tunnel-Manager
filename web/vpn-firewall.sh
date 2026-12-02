#!/bin/bash
set -euo pipefail

case "${2-}" in
    wireguard) device=paqetwg; net=10.77.42.0/24; gateway=10.77.42.1; port=51820; chain=PAQET_GW ;;
    openvpn) device=paovpn0; net=10.77.43.0/24; gateway=10.77.43.1; port=1194; chain=PAQET_GO ;;
    *) exit 2 ;;
esac
export PATH=/usr/sbin:/usr/bin:/sbin:/bin

local_rule=(-i lo -p udp --dport "$port" -m comment --comment paqet-gaming-loopback -j ACCEPT)
drop_rule=(-p udp --dport "$port" '!' -i lo -m comment --comment paqet-gaming-wg -j DROP)
cleanup() {
    iptables -w -D INPUT "${local_rule[@]}" 2>/dev/null || true
    iptables -w -D INPUT -i "$device" -j "$chain" 2>/dev/null || true
    iptables -w -D FORWARD -i "$device" -j "${chain}_OUT" 2>/dev/null || true
    iptables -w -D FORWARD -o "$device" -j "${chain}_IN" 2>/dev/null || true
    iptables -w -t nat -D POSTROUTING -s "$net" '!' -o "$device" -j "${chain}_NAT" 2>/dev/null || true
    for target in "$chain" "${chain}_OUT" "${chain}_IN"; do
        iptables -w -F "$target" 2>/dev/null || true
        iptables -w -X "$target" 2>/dev/null || true
    done
    iptables -w -t nat -F "${chain}_NAT" 2>/dev/null || true
    iptables -w -t nat -X "${chain}_NAT" 2>/dev/null || true
    if [[ $device == paqetwg ]]; then
        iptables -w -D INPUT "${drop_rule[@]}" 2>/dev/null || true
        ip6tables -w -D INPUT "${drop_rule[@]}" 2>/dev/null || true
        ip6tables-nft -w -D INPUT "${drop_rule[@]}" 2>/dev/null || true
    fi
}

case "${1-}" in
    down) cleanup ;;
    up)
        cleanup
        trap cleanup ERR
        if [[ $device == paqetwg ]]; then
            iptables -w -I INPUT "${drop_rule[@]}"
            if [[ -e /proc/net/if_inet6 ]]; then
                ip6tables -w -I INPUT "${drop_rule[@]}" 2>/dev/null || ip6tables-nft -w -I INPUT "${drop_rule[@]}"
            fi
        fi
        iptables -w -N "$chain"
        iptables -w -A "$chain" -s "$net" -d "$gateway" -p icmp --icmp-type echo-request -j ACCEPT
        iptables -w -A "$chain" -j DROP
        iptables -w -N "${chain}_OUT"
        for range in 0.0.0.0/8 10.0.0.0/8 100.64.0.0/10 127.0.0.0/8 169.254.0.0/16 172.16.0.0/12 192.0.0.0/24 192.168.0.0/16 198.18.0.0/15 224.0.0.0/3; do
            iptables -w -A "${chain}_OUT" -d "$range" -j DROP
        done
        iptables -w -A "${chain}_OUT" -s "$net" '!' -o "$device" -j ACCEPT
        iptables -w -A "${chain}_OUT" -j DROP
        iptables -w -N "${chain}_IN"
        iptables -w -A "${chain}_IN" -d "$net" -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT
        iptables -w -A "${chain}_IN" -j DROP
        iptables -w -t nat -N "${chain}_NAT"
        iptables -w -t nat -A "${chain}_NAT" -j MASQUERADE
        iptables -w -I INPUT "${local_rule[@]}"
        iptables -w -I INPUT -i "$device" -j "$chain"
        iptables -w -I FORWARD -i "$device" -j "${chain}_OUT"
        iptables -w -I FORWARD -o "$device" -j "${chain}_IN"
        iptables -w -t nat -I POSTROUTING -s "$net" '!' -o "$device" -j "${chain}_NAT"
        if [[ $(sysctl -n net.ipv4.ip_forward) != 1 ]]; then
            sysctl -qw net.ipv4.ip_forward=1
        fi
        ;;
    *) exit 2 ;;
esac
