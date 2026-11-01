# Architecture

The site router owns the WG site /24. Clients gain a NAT-based routed identity
rather than a second address on their operating systems.

1. WG-side traffic to an enabled VIP is DNATed to its bound client LAN IP.
   It is also SNATed to the bound router LAN IP, so replies always traverse the
   same NAT mapping. Conntrack reverses both translations. This is mandatory
   for every enabled mirror; direct client tunnel traffic is unaffected.
   Incoming applications see the router LAN IP as source.
2. Client packets to configured remote WG ranges, exiting the selected WG
   interface, are SNATed to that VIP.
3. Forward rules check the bound LAN interface and client IP; DHCP mode also
   enforces the direct client Ethernet source MAC. Revocation guards run
   before fw4's general established-flow acceptance.
4. LAN-to-mirror traffic gets DNAT and destination-side LAN SNAT for symmetric
   replies, including across explicitly managed LAN interfaces.
5. Multiple profiles are independent. Profiles sharing a WG interface cannot
   have ambiguous overlapping remote ranges.

UCI stores configuration in /etc/config/wgclients. The Python backend is exposed
through the narrow luci.wgclients RPC object, with separate read/write ACLs.
The browser does not receive private WG keys.

The daemon validates reservations/manual bindings and local neighbors, protects
existing routed /32s, and applies an nftables transaction to three private chains.
Historical LAN/network scopes block stale mapped conntrack flows after revocation.
Persistent history is rewritten only when its contents change.

Manual bindings carry a client-facing LAN interface; each client can enable any
subset of the networks. Mirror suffixes follow the LAN host number. A VIP is
unique across all managed LANs within one WG network.

The selected client LAN is independent of WG transport egress. Underlay routing,
peer provisioning and upstream routes remain outside this feature. The app
does not add or delete policy-routing rules.

Manual mode does not fetch upstream DHCP data or require local DHCP reservations.
Its LAN IP must be stable. Unobserved bindings may stay enabled; a conflicting
observed MAC or an invalid local reservation withdraws the mapping.

Manual mode permits the upstream gateway's Ethernet source on routed packets.
Local neighbor validation still binds the configured client MAC to its LAN IP.
