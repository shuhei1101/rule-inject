#!/bin/sh
# develop の TP-122-1 の E2E テストの層（TL-5）に limits があるかを観測する
set -eu

REPO=shuhei1101/rule-inject
FILE=docs/test-procedure/TP-122-1.yaml

if ! content=$(gh api "repos/$REPO/contents/$FILE?ref=develop" -H "Accept: application/vnd.github.raw"); then
  echo "TL-5 の limits: failed"
  echo "gh api repos/$REPO/contents/$FILE?ref=develop"
  exit 1
fi
# 層の id の行で対象の層に入り、次の層の id の行で出る
if ! printf '%s\n' "$content" | awk '/^ *(- )?id: TL-/ { in_layer = ($NF == "TL-5") } in_layer && /^ *limits:/ { found = 1 } END { exit !found }'; then
  echo "TL-5 の limits: failed"
  echo "develop の $FILE の TL-5 に limits がありません"
  exit 1
fi
echo "TL-5 の limits: ok"
