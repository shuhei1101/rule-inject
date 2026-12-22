#!/bin/sh
# workflow のテストの実行の疎通確認。test.yml が develop にあり、gh で実行の一覧を読み取れるかを確認する
set -eu

REPO=shuhei1101/rule-inject

if ! out=$(gh api "repos/$REPO/contents/.github/workflows/test.yml?ref=develop" --silent 2>&1); then
  echo "develop の test.yml: failed"
  echo "gh api repos/$REPO/contents/.github/workflows/test.yml?ref=develop"
  echo "$out"
  exit 1
fi
echo "develop の test.yml: ok"

if ! out=$(gh run list --repo "$REPO" --workflow test.yml --limit 1 --json databaseId 2>&1); then
  echo "Actions の実行の一覧: failed"
  echo "gh run list --repo $REPO --workflow test.yml --limit 1"
  echo "$out"
  exit 1
fi
echo "Actions の実行の一覧: ok"
