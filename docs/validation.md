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
