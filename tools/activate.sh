#!/bin/sh
# Run on OpenWrt after copying root/ to / and htdocs/ to /www.
# No network, WireGuard, DHCP, or full firewall reload.
set -eu
[ "$(id -u)" = 0 ] || { echo "Run as root" >&2; exit 1; }
for cmd in nft uci ubus; do
    command -v "$cmd" >/dev/null || { echo "Missing dependency: $cmd" >&2; exit 1; }
done
test -x /usr/sbin/wgclients
test -f /etc/config/wgclients
test -f /etc/nftables.d/70-wgclients.nft
test -f /usr/share/nftables.d/chain-pre/forward/50-wgclients.nft
existing="$(uci -q get firewall.wgclients_hook.path || true)"
[ -z "$existing" ] || [ "$existing" = /usr/libexec/wgclients-firewall ] || {
    echo "firewall.wgclients_hook already belongs to another path" >&2; exit 1
}
tmp="$(mktemp /tmp/wgclients-activate.XXXXXX)"
trap 'rm -f "$tmp"' EXIT INT TERM
printf 'table inet fw4 {\n' > "$tmp"
cat /etc/nftables.d/70-wgclients.nft >> "$tmp"
printf '}\n' >> "$tmp"
if ! nft list chain inet fw4 forward | grep -Fq 'jump wgclients_forward'; then
    printf 'insert rule inet fw4 forward jump wgclients_forward comment "WG LAN mirrors"\n' >> "$tmp"
fi
nft -c -f "$tmp"
nft -f "$tmp"
uci set firewall.wgclients_hook=include
uci set firewall.wgclients_hook.type=script
uci set firewall.wgclients_hook.path=/usr/libexec/wgclients-firewall
uci set firewall.wgclients_hook.fw4_compatible=1
uci commit firewall
/usr/sbin/wgclients sync
/etc/init.d/wgclients enable
/etc/init.d/wgclients start
/etc/init.d/rpcd reload
echo "Activated without a full network/firewall reload."
