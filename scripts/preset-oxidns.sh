#!/usr/bin/env bash

source "${BASH_SOURCE[0]%/*}/functions.sh" &>/dev/null

ARCH="${1:-aarch64}"
REPO='svenshi/oxidns'
ASSET="oxidns-${ARCH}-unknown-linux-musl.tar.gz"
URL="https://github.com/${REPO}/releases/latest/download/${ASSET}"
TMP_DIR="$(mktemp -d)"
trap 'rm -rf -- "${TMP_DIR}"' EXIT

curl -fsSLo "${TMP_DIR}/${ASSET}" "${URL}" || error "Failed to download [${URL}]"
tar -xzf "${TMP_DIR}/${ASSET}" -C "${TMP_DIR}" || error "Failed to extract [${ASSET}]"

[[ -x "${TMP_DIR}/oxidns" ]] || error "Missing [oxidns] in [${ASSET}]"
[[ -d "${TMP_DIR}/webui" ]] || error "Missing [webui] in [${ASSET}]"
[[ -f "${TMP_DIR}/config.yaml" ]] || error "Missing [config.yaml] in [${ASSET}]"

mkdir -p files/usr/bin files/usr/share/oxidns files/etc/oxidns
install -m 755 "${TMP_DIR}/oxidns" files/usr/bin/oxidns || error "Failed to install [oxidns]"
cp -R "${TMP_DIR}/webui" files/usr/share/oxidns/ || error "Failed to install [webui]"
sed 's|^      root: "./webui"|      root: "/usr/share/oxidns/webui"|' \
  "${TMP_DIR}/config.yaml" > files/etc/oxidns/config.yaml || error "Failed to adapt [config.yaml]"
grep -q '^      root: "/usr/share/oxidns/webui"' files/etc/oxidns/config.yaml || error "Failed to set webui root in [config.yaml]"

success "[${0##*/}] done"
exit 0
