#!/bin/sh
set -eu

. "$(dirname "$0")/common.sh"

# Pages の配信元（{ブランチ} {フォルダ}）。サイトが無ければ「無し」
observe() {
  if request "repos/$REPO/pages" --jq '.source.branch + " " + .source.path'; then
    STATE=$BODY
  elif [ "$STATUS" = 404 ]; then
    STATE=無し
  else
    return 1
  fi
}

read_with_retry "Pages の設定" observe
echo "Pages の設定（$STATE）: ok"
check_admin
