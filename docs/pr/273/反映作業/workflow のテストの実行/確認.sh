#!/bin/sh
# 検証用のブランチ test-workflow/* が origin に残っていないかを観測する
set -eu

REPO=shuhei1101/rule-inject

if ! refs=$(gh api "repos/$REPO/git/matching-refs/heads/test-workflow/" --jq '.[].ref'); then
  echo "検証用のブランチ: failed"
  echo "gh api repos/$REPO/git/matching-refs/heads/test-workflow/"
  exit 1
fi
if [ -n "$refs" ]; then
  echo "検証用のブランチ: failed"
  echo "$refs"
  exit 1
fi
echo "検証用のブランチ: ok（残っていない）"
