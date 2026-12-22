#!/bin/sh
# develop に test.yml のキャッシュがあるかを観測する
set -eu

REPO=shuhei1101/rule-inject
KEY_PREFIX="python-deps-"

key=$(gh cache list --repo "$REPO" --ref refs/heads/develop --key "$KEY_PREFIX" --limit 1 --json key --jq '.[0].key // empty')
if [ -z "$key" ]; then
  echo "develop のキャッシュ: failed"
  echo "gh cache list --repo $REPO --ref refs/heads/develop --key $KEY_PREFIX"
  exit 1
fi
echo "develop のキャッシュ: ok（$key）"
