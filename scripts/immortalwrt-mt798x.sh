#!/usr/bin/env bash
set -Eeuo pipefail

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null
success "[${0##*/}] init"

optional_step rm_pkg '*smartdns'
optional_step rm_pkg '*theme-argon'
optional_step rm_pkg '*turboacc'
optional_step rm_pkg 'zerotier'

sparse_clone main https://github.com/v8040/openwrt-packages.git luci-app-smartdns
sparse_clone main https://github.com/v8040/openwrt-packages.git luci-theme-argon
sparse_clone main https://github.com/v8040/openwrt-packages.git smartdns
sparse_clone main https://github.com/v8040/openwrt-packages.git zerotier

sed -i 's|admin/services|admin/control|g' package/mtk/applications/luci-app-eqos-mtk/root/usr/share/luci/menu.d/*.json

success "[${0##*/}] done"
exit 0
