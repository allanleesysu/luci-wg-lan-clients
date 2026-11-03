# Validation and limits

The deployed source passed:
- Python, JavaScript and ucode syntax, nft dry-run, and fw4 checks.
- DHCP reservation, first-/24, disabled reservation, MAC and duplicate checks.
- A-only, B-only and both-WG-network membership.
- Independent client LAN bindings and cross-LAN hairpin traffic.
- Duplicate VIP rejection across LANs and isolation when one LAN goes down.
- Incoming/outgoing TCP translation and ordinary Internet-path isolation.
- Blocking established mapped connections after disable.
- UI rendering with real status data, master modes and interface controls.

Live pilot checks included mapped SSH/HTTP from a WG peer, same-LAN hairpin SSH,
outbound WG HTTP, ordinary Internet HTTPS, and keeping the existing management
paths reachable. Network additions were made without a full network/WG restart.

The backend, page, RPC and firewall files retain their deployed SHA256 hashes.
The launcher and blank configuration are portable packaging additions.
Generated client inventory, credentials and private runtime binaries are omitted.

The repository test scripts are adapted to relative paths. A fresh SDK/IPK build,
a full router reboot and an authenticated interactive browser session were not
tested. The new explicit activation helper is source-installation glue and has
not been executed against the running semi-production routers.

Version 1.3.1 adds an isolated same-LAN upstream gateway regression. Version 1.3.0
fails its manual-mode forwarding case; the corrected version passes outbound
and return traffic and retains DHCP-mode MAC enforcement. Live ms01 pings to
both CVR HBB1 router addresses passed after fixing the gateway's route type.

Version 1.4.0 adds automatic symmetric inbound mirror replies. Isolated tests
cover a client with an independent route to the same WG network, a connection
to that client's direct tunnel address, and revocation of an established inbound
server-push stream. The full DHCP/manual, multi-network, multi-LAN, hairpin and
Internet isolation matrix passed. No client route is changed.

Live CVR and Kwrt deployments passed fw4 checks. From Kwrt, SER7 mirrors
10.233.11.127 and 10.235.11.127 answered without loss in the test samples.
From CVR, Kwrt's 10.233.10.118 and 10.235.10.118 answered without loss.
SER7 retained its direct 10.233.1.6 tunnel route and ordinary Internet access.
Direct-tunnel pings showed packet loss; this is not claimed as fixed by NAT.
No networking, WG, or full firewall restart was performed.

Version 1.4.1 adds UI sorting regression coverage using synthetic cases and live
router status snapshots: both directions, numeric LAN/WG IPv4 ordering, empty
addresses, stable ties, all headers, accessibility state, empty/single-row
tables, and action callbacks after sorting. Sorting performs no backend calls.
The view path is versioned to invalidate cached code on both fixed-version
Kwrt LuCI and package-timestamp-based OpenWrt LuCI. An interactive browser
session is still not part of this automated verification.

Version 1.4.2 adds a regression for successful Enable/Disable triggering a
page reload with the same saved sort. Tests also cover restored direction and
next-click behavior, later visits, WG network reorder/rename/removal, invalid
stored preferences, blocked local storage and failed storage writes.
