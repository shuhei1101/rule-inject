#!/bin/sh
set -eu

REPO=shuhei1101/rule-inject
NEW="Claude Code がファイルを触る前に、そのファイルに該当する未読のルールだけを案内し、ルールの読み忘れを防ぐプラグイン。"

CURRENT=$(gh repo view "$REPO" --json description -q .description)
echo "観測した値: $CURRENT"
if [ "$CURRENT" = "$NEW" ] && grep -qxF "$NEW" README.md; then
  echo "repository description: ok"
else
  echo "repository description: failed"
  exit 1
fi
