#!/usr/bin/env bash
set -Eeuo pipefail

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null
success "[${0##*/}] init"

optional_step sub_name 'Turbo ACC 网络加速' '网络加速'

success "[${0##*/}] done"
exit 0
