#!/bin/sh
# Disable feature-owned mappings; retain addresses, routes and firewall state.
set -eu
/etc/init.d/wgclients stop
uci show wgclients |
sed -n "s/^wgclients\.\([^.=]*\)=client$/\1/p" |
while IFS= read -r section; do
    uci set "wgclients.$section.enabled=0"
done
uci commit wgclients
/usr/sbin/wgclients sync
echo "All mirrors disabled. Start the wgclients service to resume reconciliation."
