include $(TOPDIR)/rules.mk

LUCI_NAME:=luci-app-wg-lan-clients
PKG_NAME:=luci-app-wg-lan-clients
PKG_VERSION:=1.4.0
PKG_RELEASE:=1
LUCI_TITLE:=WG LAN client address mirrors
LUCI_DEPENDS:=+luci-base +firewall4 +rpcd-mod-ucode +python3-light +python3-urllib +ip-full +wireguard-tools
LUCI_PKGARCH:=all
LUCI_MAINTAINER:=allanlee

include $(TOPDIR)/feeds/luci/luci.mk

# The repository owner can add a project license.
