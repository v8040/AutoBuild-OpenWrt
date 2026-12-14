#!/usr/bin/env bash

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null
success "[${0##*/}] init"

rm_pkg '*argon-config'
rm_pkg '*control-timewol'
rm_pkg '*ddns-go'
rm_pkg '*onliner'
rm_pkg '*pushbot'
rm_pkg '*smartdns'
rm_pkg '*theme-argon'
rm_pkg '*turboacc'
rm_pkg '*zerotier'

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

set_argon_bg
sub_name 'Argon 主题设置' '主题设置'
sub_name 'DDNS-Go' 'DDNSGO'

sed -i 's|admin/services|admin/control|g' package/mtk/applications/luci-app-eqos-mtk/root/usr/share/luci/menu.d/*.json

success "[${0##*/}] done"
exit 0
