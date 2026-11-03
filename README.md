# LuCI WG LAN Clients

Version **1.4.2**, exported from the working Kwrt deployment.

Give selected LAN clients a mirrored IPv4 address in one or more existing
WireGuard site networks. Clients keep their LAN addresses; the site router
performs scoped DNAT/SNAT. No client WireGuard installation or extra client
address is required when traffic follows the site-router path.

Open **Network → WG LAN Clients** in LuCI. Click any client-table header to
sort ascending; click it again to sort descending. LAN and WG IPv4 addresses
sort numerically, with missing addresses last. Arrows show the active direction.
The browser remembers the column and direction after enabling/disabling clients,
refreshing, or returning to the page. Preferences use local storage per router
origin and browser profile; clearing site data resets them.

## Modes and interfaces

- **DHCP server mode:** only unique, enabled local DHCP reservations in the
  selected LAN's first /24 are eligible.
- **Non-DHCP server mode:** add a client by MAC and bind its client-facing LAN
  interface. The local neighbor table can supply its LAN IP; enter it manually
  when offline or ambiguous. No upstream DHCP server is queried.

Manual clients can bind different interfaces simultaneously. The client-facing
LAN is independent of the physical uplink carrying WG packets. Each WG network
selects an existing WG interface, a site /24, and its remote WG prefixes.

Each client independently enables any subset of the WG networks. For example,
LAN 10.234.0.99 may mirror to 10.233.11.99, 10.235.11.99, or both. Host suffixes
.2–.254 are usable. Router addresses, duplicate mirrors across LANs, and
pre-existing explicit routed WG /32 addresses are protected.

## Requirements

OpenWrt with LuCI, firewall4/nftables, rpcd's ucode plugin, ip-full, UCI/ubus,
configured WG interfaces, and Python 3. The tested OpenWrt standard-library set
is supplied by python3-light plus python3-urllib.

The portable launcher retains the deployed Kwrt private runtime at
/opt/wgclients-python when present, otherwise it uses /usr/bin/python3.
Runtime binaries are not vendored.

This app does not create WG peers, alter transport uplinks, or configure upstream
gateways. Peer AllowedIPs and routes must already carry the site's mirror /24.

## Install

Back up the target router and use packages matching its firmware. In particular,
custom Kwrt kernel modules are not interchangeable with arbitrary official ones.

To build with an OpenWrt SDK that has the LuCI feed:
~~~
git clone <this-repository-url> package/luci-app-wg-lan-clients
make package/luci-app-wg-lan-clients/compile V=s
~~~

For source installation, install the dependencies, copy root/ to / and htdocs/
to /www, and preserve an existing /etc/config/wgclients. The supplied template
contains no networks or clients. These files must be executable:
~~~
/usr/sbin/wgclients
/usr/libexec/wgclients-firewall
/etc/init.d/wgclients
~~~

Explicitly activate after the files are installed:
~~~
sh tools/activate.sh
~~~

Activation adds only feature-owned chains and the forward jump, registers its
fw4 restoration hook, starts reconciliation and reloads rpcd. It does not restart
networking, WireGuard, DHCP, or the full firewall. Refresh LuCI afterward.
The versioned view filename prevents browsers from reusing older page code,
including on firmware with a fixed LuCI resource cache version.

Configure the master mode, client-side interface bindings, existing WG networks,
and per-client memberships in the page. New mappings are disabled by default.

An SDK/IPK build and the new activation helper have not yet been verified on a
fresh installation. The deployed source itself passed the tests described below.

## Routing and application behavior

If the site peer is not the clients' gateway, the actual default gateway needs a
route to the **entire remote WG range** via the peer's stable LAN IP. A route
only to the site's mirror /24 does not cover other WG sites. Use route type
unicast when specifying a next-hop gateway; type local is not a forwarding route.

Manual LAN IPs must stay stable. For every inbound mirrored connection, the
router also translates its source to the destination-side router LAN IP.
This guarantees replies return through the mapping router, even when the client
has its own tunnel to the same WG network. This behavior is automatic, with no
per-client switch. Applications see the router LAN IP as the incoming source.

Connections addressed to the client's own direct WG address remain on that
direct tunnel; the mirror does not reconfigure client routes. Client-initiated
traffic follows the client's routes, and only traffic passing through the site
router receives a mirrored identity. Existing connections retain their previous
NAT state; reconnect to use the new behavior.

Same-LAN and cross-managed-LAN clients can use mirrors as application endpoints.
Hairpin/cross-LAN traffic shows the destination-side router LAN IP as its source.
NAT does not rewrite IPs inside application payloads or extend broadcast discovery.

Switches affect only the feature's mappings. Disabling one blocks its established
mapped connections as well as new ones. Ordinary Internet/uplink traffic and
unselected clients retain the router's previous policy.

## Source and tests

- htdocs/: LuCI JavaScript page.
- root/: backend, RPC/ACL/menu, init service and nftables hooks.
- tools/: activation, feature-disable and export verification.
- tests/: policy and isolated network-namespace tests.
- docs/: architecture, validation and deployment provenance.

Backend, UI, RPC and firewall code are exported unchanged from Kwrt. The portable
launcher and empty config template are packaging additions. Live client bindings,
keys, generated history and router backups are excluded.

~~~
python3 -m py_compile root/usr/libexec/wgclients.py
node tests/test_ui_sort.js
node --check htdocs/luci-static/resources/view/network/wgclients_v1_4_2.js
python3 tests/test_policy.py
sudo python3 tests/test_network.py
python3 tools/check-export.py
~~~

Network tests require Linux, root, ip, nft, network namespaces and the veth driver.
They use isolated namespaces and clean them up without editing live interfaces.
See docs/validation.md.

No project license is selected in this initial export; the owner can add one.

## Operations

~~~
wgclients status
wgclients sync
/etc/init.d/wgclients status
sh tools/disable-mirrors.sh
~~~

The service rechecks eligibility every 20 seconds. fw4 reloads restore mappings
through the include hook. Reconciliation updates only wgclients_* chains.

Manual-mode packets may arrive through the upstream gateway with its Ethernet
MAC. They are matched by bound LAN and client IPv4; the configured client MAC
is still checked against observed neighbors. DHCP mode keeps direct L2 checks.
