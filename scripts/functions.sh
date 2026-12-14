#!/usr/bin/env bash
export TERM='xterm-256color'
if command -v tput &>/dev/null; then
  declare -grA COLORS=(
    ['NC']="$(tput sgr0)"
    ['ERROR']="$(tput setaf 1)"
    ['SUCCESS']="$(tput setaf 2)"
    ['INFO']="$(tput setaf 3)"
    ['BLUE']="$(tput setaf 4)"
    ['WARNING']="$(tput setaf 5)"
  )
else
  declare -grA COLORS=(
    ['NC']='\033[0m'
    ['ERROR']='\033[0;31m'
    ['SUCCESS']='\033[0;32m'
    ['INFO']='\033[0;33m'
    ['BLUE']='\033[0;34m'
    ['WARNING']='\033[0;35m'
  )
fi
_log() {
  local PREFIX="$1"
  local MESSAGE="$2"
  local STATUS_CODE="${3:-0}"
  local SHOW_TIME="${4:-1}"
  local COLOR="${COLORS[$PREFIX]}"
  local OUTPUT_STREAM=$((STATUS_CODE != 0 ? 2 : 1))
  local TIMESTAMP
  if [[ "$SHOW_TIME" == '1' ]]; then
    printf -v TIMESTAMP '%(%Y-%m-%d %H:%M:%S)T' -1
    printf '%b%s%b [ %b%s%b ] %s\n' \
      "${COLORS[BLUE]}" "$TIMESTAMP" "${COLORS[NC]}" \
      "$COLOR" "$PREFIX" "${COLORS[NC]}" \
      "$MESSAGE" >&"$OUTPUT_STREAM"
  else
    printf '[ %b%s%b ] %s\n' \
      "$COLOR" "$PREFIX" "${COLORS[NC]}" \
      "$MESSAGE" >&"$OUTPUT_STREAM"
  fi
  [[ "$PREFIX" == 'ERROR' ]] && exit "$STATUS_CODE"
  return "$STATUS_CODE"
}
info() { _log 'INFO' "$*" 0 0; }
success() { _log 'SUCCESS' "$*" 0 0; }
warning() { _log 'WARNING' "$*" 0 0; }
error() { _log 'ERROR' "$*" 1 0; }
optional_step() {
  "$@" || warning 'Optional step failed' >&2
}
normalize_lang_mk() {
  local TARGET_DIR="${1:-}" PKG_NAME="${2:-}"
  [[ -d "$TARGET_DIR" ]] || return 0
  [[ -n "$PKG_NAME" ]] || PKG_NAME="$(basename "$TARGET_DIR")"
  local -a SPECS=(
    'rust:rust-package.mk'
    'rust:rust-values.mk'
    'rust:rust-host-build.mk'
    'golang:golang-package.mk'
    'golang:golang-host-build.mk'
    'golang:golang-values.mk'
  )
  local -a FILES=()
  local SPEC LANG_DIR MK TARGET FILE MATCHED WARNED=' '
  while IFS= read -r -d '' FILE; do
    FILES+=("$FILE")
  done < <(find "$TARGET_DIR" -maxdepth 3 -name Makefile -print0 2>/dev/null || printf '%s\n' 'Warning: find Makefiles failed' >&2)
  ((${#FILES[@]})) || return 0
  for SPEC in "${SPECS[@]}"; do
    LANG_DIR="${SPEC%%:*}"
    MK="${SPEC#*:}"
    if [[ -f "include/$MK" ]]; then
      TARGET="\$(INCLUDE_DIR)/$MK"
    elif [[ -f "feeds/packages/lang/$LANG_DIR/$MK" ]]; then
      TARGET="\$(TOPDIR)/feeds/packages/lang/$LANG_DIR/$MK"
    else
      TARGET=''
    fi
    for FILE in "${FILES[@]}"; do
      MATCHED="$(grep -E "^[[:space:]]*-?include[[:space:]]+([^[:space:]]*/)?${MK//./\\.}([[:space:]]*)$" "$FILE" 2>/dev/null || true)"
      [[ -n "$MATCHED" ]] || continue
      if [[ -z "$TARGET" ]]; then
        [[ "$WARNED" == *" $MK "* ]] && continue
        WARNED="$WARNED$MK "
        warning "Unresolved [$MK] in [$PKG_NAME]"
        continue
      fi
      [[ "$MATCHED" == "include $TARGET" ]] && continue
      info "Normalized [$MK -> $TARGET] in [$PKG_NAME]"
      MK_NAME="$MK" MK_TARGET="$TARGET" perl -pi -e 's/^ *-?include[ \t]+(?:[^\s]*\/)?\Q$ENV{MK_NAME}\E[ \t]*$/include $ENV{MK_TARGET}/' -- "$FILE" || warning "Failed to normalize [$MK] in [$PKG_NAME]"
    done
  done
  return 0
}
sparse_clone() {
  local BRANCH="$1" REPOURL="$2"
  shift 2
  [[ -z "$BRANCH" || -z "$REPOURL" || $# -eq 0 ]] && return 1
  local -a REPODIRS=()
  local CACHE_DIR REPODIR TARGET_DIR PKG_NAME
  for REPODIR in "$@"; do
    REPODIR="${REPODIR%/}"
    [[ -n "$REPODIR" ]] && REPODIRS+=("$REPODIR")
  done
  ((${#REPODIRS[@]})) || return 1
  CACHE_DIR="$(mktemp -d)"
  trap 'rm -rf -- "${CACHE_DIR}"' RETURN
  if ! git clone -q --branch="$BRANCH" --depth=1 --no-tags --filter=blob:none --sparse "$REPOURL" "$CACHE_DIR" &>/dev/null; then
    warning "Failed to clone repository $REPOURL (branch: $BRANCH)"
    return 0
  fi
  if ! git -C "$CACHE_DIR" sparse-checkout set "${REPODIRS[@]}" &>/dev/null; then
    warning "Failed to sparse-checkout directories [${REPODIRS[*]}] from $REPOURL"
    return 0
  fi
  mkdir -p package
  for REPODIR in "${REPODIRS[@]}"; do
    rsync -a --delete "$CACHE_DIR/$REPODIR" package
    TARGET_DIR="package/$(basename "$REPODIR")"
    PKG_NAME="$(basename "$TARGET_DIR")"
    if [[ -d "$TARGET_DIR" ]]; then
      # shellcheck disable=SC2016
      find "$TARGET_DIR" -maxdepth 3 -name Makefile -exec sed -i \
        -e 's|\.\./\.\./luci\.mk|$(TOPDIR)/feeds/luci/luci.mk|g' \
        -e 's|\.\./\.\./package\.mk|$(INCLUDE_DIR)/package.mk|g' \
        -e 's|\.\./\.\./kernel\.mk|$(INCLUDE_DIR)/kernel.mk|g' \
        -e 's|\.\./\.\./nls\.mk|$(INCLUDE_DIR)/nls.mk|g' \
        -e 's|PKG_SOURCE_URL:=@GHREPO|PKG_SOURCE_URL:=https://github.com|g' \
        -e 's|PKG_SOURCE_URL:=@GHCODELOAD|PKG_SOURCE_URL:=https://codeload.github.com|g' \
        {} +
      normalize_lang_mk "$TARGET_DIR" "$PKG_NAME"
      success "Sparse cloned [$PKG_NAME]"
    fi
  done
}
rm_pkg() {
  local TARGET="$1"
  [[ -z "$TARGET" ]] && return 1
  local -a DIRS=()
  mapfile -d '' DIRS < <(find package feeds -maxdepth 5 -regextype posix-extended \
    -regex 'package/(boot|devel|firmware|kernel|libs)' -prune -o \
    -type d -iname "$TARGET" \
    -exec test -e '{}/Makefile' \; \
    -print0 -prune 2>/dev/null)
  if ! ((${#DIRS[@]})); then
    warning "Not found [$TARGET]"
  elif ! { printf '%s\0' "${DIRS[@]}" | xargs -0r rm -rf -- &&
    for DIR in "${DIRS[@]}"; do info "Removed [$DIR]"; done; }; then
    warning "Failed to remove [$TARGET]"
  fi
}
rm_dep() {
  local TARGET_PATTERN="$1"
  [[ -z "$TARGET_PATTERN" ]] && return 1
  local PERL_REGEX
  PERL_REGEX=$(echo "$TARGET_PATTERN" | sed 's/[^a-zA-Z0-9_*]/\\&/g; s/\*/\\S*/g')
  REMOVE_REGEX="$PERL_REGEX" find package feeds -type f -name 'Makefile' -exec perl -i -0777 -pe '
    $p = $ENV{REMOVE_REGEX};
    s/(\s)\+?$p/$1/g;
    s/^\s*\\\s*\n//mg;
    s/\\\s*\n(?=\s*(\n|$))/\n/g;
    s/\n{3,}/\n\n/g;
  ' {} +
}
sub_name() {
  local SEARCH_TEXT="$1" NEW_TEXT="$2"
  [[ -z "$SEARCH_TEXT" ]] && return 1
  local ESCAPED_SEARCH
  ESCAPED_SEARCH="$(printf '%s\n' "$SEARCH_TEXT" | sed -e 's/[]\/$*.^|[]/\\&/g')"
  local ESCAPED_NEW
  ESCAPED_NEW="$(printf '%s\n' "$NEW_TEXT" | sed -e 's/|/\\|/g')"
  local -a FILES=()
  mapfile -d '' FILES < <(grep -rIlFZ --include=\*.{htm,js,json,lua,po} \
    -- "$SEARCH_TEXT" package feeds 2>/dev/null)
  if ! ((${#FILES[@]})); then
    warning "Not found [$SEARCH_TEXT]"
  elif ! { printf '%s\0' "${FILES[@]}" | xargs -0r sed -i "s|$ESCAPED_SEARCH|$ESCAPED_NEW|g" -- &&
    for FILE in "${FILES[@]}"; do info "Modified [$FILE]"; done; }; then
    warning "Failed to replace [$SEARCH_TEXT -> $NEW_TEXT]"
  fi
}

jq_menu() {
  local FILE="$1" FILTER="$2"
  [[ -z "$FILE" || -z "$FILTER" ]] && return 1
  [[ -f "$FILE" ]] || {
    warning "Menu file not found [$FILE]"; return 1
  }
  command -v jq &>/dev/null || {
    warning "jq not installed, skipping [$FILE]"; return 1
  }
  local RES
  if ! RES="$(jq "$FILTER" "$FILE" 2>/dev/null)"; then
    warning "jq failed on [$FILE]"
    return 1
  fi
  [[ -n "$RES" ]] || {
    warning "jq produced empty output for [$FILE]"; return 1
  }
  printf '%s\n' "$RES" >"$FILE"
  info "Updated menu [$FILE]"
}

set_argon_bg() {
  local SRC="$GITHUB_WORKSPACE/images/bg1.jpg"
  local THEME_DIR='package/luci-theme-argon/htdocs/luci-static/argon'
  [[ -f "$SRC" ]] || {
    warning "Not found [$SRC]"; return 1
  }
  [[ -d "$THEME_DIR" ]] || {
    warning "Not found [$THEME_DIR]"; return 1
  }
  mkdir -p "$THEME_DIR/background"
  cp -f "$SRC" "$THEME_DIR/background/bg1.jpg"
  if [[ -f "$THEME_DIR/img/bg1.jpg" ]]; then
    cp -f "$SRC" "$THEME_DIR/img/bg1.jpg"
  fi
  success 'Replaced [Argon background]'
}

patch_apk_version() {
  local TARGET='scripts/apk-version.sh'
  local UPSTREAM='scripts/apk-version.upstream'
  local SRC_DIR SOURCE
  [[ -f "$UPSTREAM" || -f "$TARGET" ]] || return 0
  SRC_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
  SOURCE="$SRC_DIR/apk-version-compat.sh"
  [[ -f "$SOURCE" ]] || {
    warning "Not found [$SOURCE]"; return 1
  }
  if [[ ! -f "$UPSTREAM" ]] && ! mv -f -- "$TARGET" "$UPSTREAM"; then
    warning "Failed to backup [$TARGET]"
    return 1
  fi
  if ! { cp -f -- "$SOURCE" "$TARGET" && chmod +x "$TARGET"; }; then
    warning "Failed to patch [$TARGET]"
    return 1
  fi
  success "Patched [$TARGET]"
}
