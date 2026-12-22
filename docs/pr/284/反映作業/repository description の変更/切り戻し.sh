#!/bin/sh
set -eu

REPO=shuhei1101/rule-inject
OLD="Claude Code がファイルを触る前に、そのファイルに当たるルールをコンテキストへ案内するプラグイン。"

if ! ERR=$(gh repo edit "$REPO" --description "$OLD" 2>&1); then
  echo "repository description の書き戻し: failed"
  echo "gh repo edit $REPO --description \"$OLD\""
  echo "$ERR"
  exit 1
fi
echo "repository description の書き戻し: changed"
