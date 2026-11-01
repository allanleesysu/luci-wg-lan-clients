# Changelog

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
