#!/bin/sh
set -eu

REPO=shuhei1101/rule-inject

if ! OUT=$(gh repo view "$REPO" --json description -q .description 2>&1); then
  echo "GitHub のリポジトリ: failed"
  echo "gh repo view $REPO --json description"
  echo "$OUT"
  exit 1
fi
echo "GitHub のリポジトリ: ok"
