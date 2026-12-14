#!/usr/bin/env bash
set -Eeuo pipefail

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null
success "[${0##*/}] init"

optional_step rm_pkg '*control-timewol'
optional_step rm_pkg '*ddns-go'
optional_step rm_pkg '*lxc'
optional_step rm_pkg '*onliner'
optional_step rm_pkg '*pushbot'
optional_step rm_pkg '*smartdns'
optional_step rm_pkg '*theme-argon'
optional_step rm_pkg '*turboacc'
optional_step rm_pkg '*zerotier'

sparse_clone main https://github.com/v8040/openwrt-packages.git \
  ddns-go \
  luci-app-argon-config \
  luci-app-control-timewol \
  luci-app-ddns-go \
  luci-app-onliner \
  luci-app-pushbot \
  luci-app-smartdns \
  luci-app-zerotier \
  luci-theme-argon \
  smartdns \
  zerotier

optional_step set_argon_bg
optional_step sub_name 'Argon 主题设置' '主题设置'
optional_step sub_name 'DDNS-Go' 'DDNSGO'

sed -i 's|admin/services|admin/control|g' package/mtk/applications/luci-app-eqos-mtk/root/usr/share/luci/menu.d/*.json

success "[${0##*/}] done"
exit 0
