#!/usr/bin/env bash
set -Eeuo pipefail

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null
success "[${0##*/}] init"

# Remove packages
optional_step rm_pkg '*adguardhome'
optional_step rm_pkg '*amlogic'
optional_step rm_pkg '*argon-config'
optional_step rm_pkg '*attendedsysupgrade*'
optional_step rm_pkg '*bypass'
optional_step rm_pkg '*ddns-go'
optional_step rm_pkg '*ddnsto'
optional_step rm_pkg '*lxc'
optional_step rm_pkg '*mosdns'
optional_step rm_pkg '*nlbwmon*'
optional_step rm_pkg '*onliner'
optional_step rm_pkg '*openclash'
optional_step rm_pkg '*passwall*'
optional_step rm_pkg '*pushbot'
optional_step rm_pkg '*qbittorrent*'
optional_step rm_pkg '*shadowsocks*'
optional_step rm_pkg '*smartdns'
optional_step rm_pkg '*ssr*'
optional_step rm_pkg '*tailscale*'
optional_step rm_pkg '*theme-argon'
optional_step rm_pkg '*transmission*'
optional_step rm_pkg '*trojan*'
optional_step rm_pkg '*v2ray*'
optional_step rm_pkg '*xray*'
optional_step rm_pkg 'dnsproxy'

rm_dep '*attendedsysupgrade*'

# Add packages
git clone -q --depth=1 'https://github.com/jerrykuku/luci-app-argon-config.git' 'package/luci-app-argon-config'
git clone -q --depth=1 'https://github.com/jerrykuku/luci-theme-argon.git' 'package/luci-theme-argon'
git clone -q --depth=1 'https://github.com/sbwml/luci-app-mosdns.git' 'package/mosdns'
git clone -q --depth=1 'https://github.com/sbwml/v2ray-geodata.git' 'package/v2ray-geodata'
git clone -q --depth=1 'https://github.com/Zerogiven-OpenWRT-Packages/luci-app-podman.git' 'package/luci-app-podman'
git clone -q --depth=1 'https://github.com/zzsj0928/luci-app-pushbot.git' 'package/luci-app-pushbot'

sparse_clone 'main' 'https://github.com/linkease/nas-packages-luci.git' 'luci/luci-app-ddnsto'
sparse_clone 'main' 'https://github.com/ophub/luci-app-amlogic.git' 'luci-app-amlogic'
sparse_clone 'main' 'https://github.com/v8040/openwrt-packages.git' 'luci-app-control-timewol'
sparse_clone 'main' 'https://github.com/v8040/openwrt-packages.git' 'luci-app-onliner'
sparse_clone 'master' 'https://github.com/immortalwrt/luci.git' 'applications/luci-app-ddns-go'
sparse_clone 'master' 'https://github.com/immortalwrt/luci.git' 'applications/luci-app-lxc'
sparse_clone 'master' 'https://github.com/immortalwrt/luci.git' 'applications/luci-app-smartdns'
sparse_clone 'master' 'https://github.com/immortalwrt/luci.git' 'applications/luci-app-tailscale-community'
sparse_clone 'master' 'https://github.com/immortalwrt/packages.git' 'net/ddns-go'
sparse_clone 'master' 'https://github.com/immortalwrt/packages.git' 'net/smartdns'
sparse_clone 'master' 'https://github.com/immortalwrt/packages.git' 'net/tailscale'
sparse_clone 'master' 'https://github.com/immortalwrt/packages.git' 'utils/lxc'
sparse_clone 'master' 'https://github.com/immortalwrt/packages.git' 'utils/rpcd-mod-lxc'
sparse_clone 'master' 'https://github.com/linkease/nas-packages.git' 'network/services/ddnsto'
sparse_clone 'master' 'https://github.com/vernesong/OpenClash.git' 'luci-app-openclash'

# Requires golang latest version
rm -rf feeds/packages/lang/golang
git clone -q --depth=1 'https://github.com/sbwml/packages_lang_golang.git' 'feeds/packages/lang/golang'

TS_TAGS='ts_include_cli,ts_omit_aws,ts_omit_bird,ts_omit_completion,ts_omit_kube,ts_omit_systray,ts_omit_taildrop,ts_omit_tap,ts_omit_tpm,ts_omit_relayserver,ts_omit_capture,ts_omit_syspolicy,ts_omit_debugeventbus,ts_omit_webclient'
sed -i "s/^\(GO_PKG_TAGS:=\).*/\1$TS_TAGS/" package/tailscale/Makefile
sed -i 's/^\(LUCI_DEPENDS:=+mosdns\)[[:space:]]*.*/\1/' package/mosdns/luci-app-mosdns/Makefile
sed -i '/^LUCI_DEPENDS[[:space:]]*:=/{/+podman/!s/$/ +podman/}' package/luci-app-podman/Makefile

# Change default theme background
[[ -f "$GITHUB_WORKSPACE/images/bg1.jpg" ]] && cp -f "$GITHUB_WORKSPACE/images/bg1.jpg" package/luci-theme-argon/htdocs/luci-static/argon/img/bg1.jpg

# Samba root restriction removal & Remove auto-share configuration
sed -i 's/invalid users = root/#&/g' feeds/packages/net/samba4/files/smb.conf.template
rm -f feeds/packages/net/samba4/files/{smb.auto,uci_defaults_samba}
sed -i '/hotplug.d/d; /uci-defaults/d' feeds/packages/net/samba4/Makefile

# Modify bash configuration
echo "HISTFILE='/dev/null'" >>feeds/packages/utils/bash/files/etc/bash.bashrc
rm -f package/base-files/files/etc/profile.d/apk-cheatsheet.sh

# Modify ttyd auto login
sed -i 's|/bin/login|/usr/libexec/login.sh|g' feeds/packages/utils/ttyd/files/ttyd.config

# Adjust menu
sed -i 's|"admin", "services"|"admin", "vpn"|g' package/luci-app-openclash/luasrc/controller/*.lua
sed -i 's|"admin", "services"|"admin", "vpn"|g' package/luci-app-openclash/luasrc/model/cbi/openclash/*.lua
sed -i 's|"admin", "services"|"admin", "vpn"|g' package/luci-app-openclash/luasrc/view/openclash/*.htm
sed -i 's|admin/network|admin/control|g' feeds/luci/applications/luci-app-sqm/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/nas|g' feeds/luci/applications/luci-app-hd-idle/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/nas|g' feeds/luci/applications/luci-app-ksmbd/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/nas|g' feeds/luci/applications/luci-app-minidlna/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/nas|g' feeds/luci/applications/luci-app-samba4/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/system|g' feeds/luci/applications/luci-app-ttyd/root/usr/share/luci/menu.d/*.json
sed -i 's|admin/services|admin/vpn|g' package/luci-app-tailscale-community/root/usr/share/luci/menu.d/*.json

optional_step jq_menu 'feeds/luci/applications/luci-app-dockerman/root/usr/share/luci/menu.d/luci-app-dockerman.json' \
  'with_entries(
    .key |= sub("admin/services/dockerman"; "admin/docker") |
    if .key == "admin/docker" then .value += {title: "Docker", order: 35} else . end |
    if .value.action.path then .value.action.path |= sub("admin/services/dockerman"; "admin/docker") else . end
  )'
optional_step jq_menu 'package/luci-app-podman/root/usr/share/luci/menu.d/luci-app-podman.json' \
  '.["admin/podman"].order = 36'

# Modify default IP and hostname
sed -i "s|192\.168\.[0-9]*\.[0-9]*|$OPENWRT_IP|g" package/base-files/files/bin/config_generate
sed -i "s/hostname='.*'/hostname='OpenWrt'/g" package/base-files/files/bin/config_generate
sed -i 's/NAME="[^"]*"/NAME="OpenWrt"/' package/base-files/files/usr/lib/os-release
sed -i "s/VERSION=\"[^\"]*\"/VERSION=\"R$(date '+%m.%d' | sed 's|^0||; s|\.0|.|g')\"/" package/base-files/files/usr/lib/os-release
sed -i 's/OPENWRT_RELEASE="[^"]*"/OPENWRT_RELEASE="OpenWrt"/' package/base-files/files/usr/lib/os-release
sed -i "s/DISTRIB_RELEASE='[^']*'/DISTRIB_RELEASE='OpenWrt'/" package/base-files/files/etc/openwrt_release
sed -i "s/DISTRIB_DESCRIPTION='[^']*'/DISTRIB_DESCRIPTION='OpenWrt '/" package/base-files/files/etc/openwrt_release
sed -i "s/DISTRIB_REVISION='[^']*'/DISTRIB_REVISION='R$(date '+%m.%d' | sed 's|^0||; s|\.0|.|g')'/" package/base-files/files/etc/openwrt_release

# Modify plugin names
optional_step sub_name 'Argon 主题设置' '主题设置'
optional_step sub_name 'DDNS-Go' 'DDNSGO'
optional_step sub_name 'DDNSTO 远程控制' 'DDNSTO'
optional_step sub_name 'KMS 服务器' 'KMS激活'
optional_step sub_name 'LXC 容器管理器' 'LXC容器'
optional_step sub_name 'SQM 队列管理' 'SQM管理'
optional_step sub_name 'UPnP IGD 和 PCP' 'UPnP设置'
optional_step sub_name '动态 DNS' '动态DNS'
optional_step sub_name '解除网易云音乐播放限制' '音乐解锁'

success "[${0##*/}] done"
exit 0
