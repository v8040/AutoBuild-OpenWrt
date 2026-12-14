#!/usr/bin/env sh
DIR=${0%/*}
[ "$DIR" = "$0" ] && DIR=.

sed -E \
  -e 's/[+-]([0-9a-f]*[a-f][0-9a-f]*)(-r[0-9]+)?$/~\1\2/' \
  -e 's/~(alpha|beta|pre|rc|git|svn|cvs|hg|p)\.?([0-9]*)(-r[0-9]+)?$/_\1\2\3/' \
  -e 's/~([0-9a-f]+)(-r[0-9]+)?$/@APK_HASH@\1\2/' \
  -e 's/~[^ ]*(-r[0-9]+)$/\1/' \
  -e 's/~[^ ]*$//' \
  -e 's/@APK_HASH@/~/' |
  sh "$DIR/apk-version.upstream"
