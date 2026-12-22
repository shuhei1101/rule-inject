#!/bin/sh
# develop で test.yml のジョブ cache を動かした最新の実行を待ち、develop のキャッシュが作られた状態にする。
# ジョブ cache は workflow_dispatch で起動できず、マージの squash commit が test.yml を変えるため、develop への push で起動した実行を待つ。
# 後から develop に入った commit は test.yml を起動しない場合があるため、commit では絞らない
set -eu

REPO=shuhei1101/rule-inject
KEY_PREFIX="python-deps-"
# 実行が API に現れるまで待つ上限（10 秒ごとに 30 回 = 5 分。push から実行の作成までの遅れを吸収する）
WAIT_TRIES=30
WAIT_INTERVAL=10

# 前提確認
if [ $# -gt 1 ] || { [ $# -eq 1 ] && [ "$1" != "--dry-run" ]; }; then
  echo "前提確認: failed"
  echo "受け付ける引数は --dry-run だけです: $*"
  exit 1
fi
if ! gh api "repos/$REPO/contents/.github/workflows/test.yml?ref=develop" --silent; then
  echo "前提確認: failed"
  echo "gh api repos/$REPO/contents/.github/workflows/test.yml?ref=develop"
  exit 1
fi
echo "前提確認: ok（develop に test.yml がある）"

# 計画（--dry-run もここを通る）
n=$(gh cache list --repo "$REPO" --ref refs/heads/develop --key "$KEY_PREFIX" --limit 1 --json key --jq 'length')
if [ "$n" != "0" ]; then
  echo "develop のキャッシュの作成: skipped（キーの接頭辞 $KEY_PREFIX のキャッシュが develop にある）"
  exit 0
fi
if [ "${1:-}" = "--dry-run" ]; then
  echo "develop のキャッシュの作成: changed（develop の最新の push・schedule の実行のジョブ cache の成功を待つ）"
  exit 0
fi

# 適用（develop の最新の push・schedule の実行を探して終わるまで待つ）
i=0
run_id=""
while [ $i -lt $WAIT_TRIES ]; do
  run_id=$(gh run list --repo "$REPO" --workflow test.yml --branch develop --json databaseId,event \
    --jq '[.[] | select(.event == "push" or .event == "schedule")][0].databaseId // empty')
  if [ -n "$run_id" ]; then
    break
  fi
  i=$((i + 1))
  sleep "$WAIT_INTERVAL"
done
if [ -z "$run_id" ]; then
  echo "実行の検索: failed"
  echo "gh run list --repo $REPO --workflow test.yml --branch develop"
  echo "develop の push・schedule の実行が $((WAIT_TRIES * WAIT_INTERVAL)) 秒で見つかりません"
  exit 1
fi
echo "実行の検索: ok（$run_id）"
if ! gh run watch "$run_id" --repo "$REPO" --exit-status > /dev/null; then
  echo "ジョブ cache の実行: failed"
  echo "gh run watch $run_id --repo $REPO --exit-status"
  gh run view "$run_id" --repo "$REPO" --log-failed | tail -50
  exit 1
fi
echo "develop のキャッシュの作成: changed（実行 $run_id）"
