# Changelog

## 1.4.2

Remember client sorting in browser local storage and restore it after
Enable/Disable reloads and later page visits. Stable column identifiers retain
WG selection when networks are reordered or renamed. Missing columns, malformed
preferences and blocked storage safely fall back to the original order.
Use a new versioned view path to bypass cached v1.4.1 code.

## 1.4.1

Add ascending/descending sorting to every client-table header, including WG
address columns. IPv4 addresses sort numerically, missing addresses stay last,
and equal values retain their original order. Header buttons support keyboard
activation and expose direction through arrows and aria-sort. Existing row
actions remain bound to their clients.

Use a versioned view filename and update the menu action so ordinary page
reloads fetch the new code even on LuCI builds with fixed resource versions.
Add UI sorting regression tests.

## 1.4.0

Make symmetric replies automatic for all inbound WG mirror connections.
Source NAT to the bound router LAN IP prevents clients with independent WG
routes from replying through the wrong tunnel. No return-path setting is needed.
Connections to a client's own WG address keep their direct tunnel path.
Applications receiving mirrored connections see the router LAN IP as source.

Add reverse-flow revocation guards and tests for independent client tunnels,
direct-tunnel connections, and established incoming server-push revocation.
Existing connections keep their previous NAT state until reconnected.

## 1.3.1

Fix manual-mode traffic forwarded by a separate upstream LAN gateway.

Such packets keep the client's IPv4 source but carry the gateway's Ethernet
source MAC. The previous direct-client MAC rule dropped them before SNAT.
Manual-mode packet matching now uses the bound client IPv4 and LAN interface;
the controller still validates the configured client MAC against observed local
neighbors. DHCP-server mode retains direct client Ethernet source enforcement.

Add an isolated regression with a separate gateway on the same LAN. It checks
outbound and return paths through that gateway and preserves DHCP-mode behavior.

Gateway routes for remote WG networks must use type unicast, not local.

## 1.3.0

Initial export of the deployed LuCI WG LAN client mirror function.
