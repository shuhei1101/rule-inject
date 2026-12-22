#!/bin/sh
# tests/e2e/workflow/ のテストを全件実行し、メモリの最大値と所要時間を出力する。リポジトリの直下で実行する。
# 検証用のブランチ test-workflow/* と、そのブランチのキャッシュは、テストが削除する
set -eu

REPO=shuhei1101/rule-inject
KEY_PREFIX="python-deps-"
TARGET=tests/e2e/workflow
# 測定の前の仮の上限。時間は、実行 15 回（14 件と取り消しの 2 回目）× ジョブの上限 23 分を切り上げた値
MEMORY_MAX=2G
RUNTIME_MAX_SEC=21600

# 前提確認
if [ $# -gt 1 ] || { [ $# -eq 1 ] && [ "$1" != "--dry-run" ]; }; then
  echo "前提確認: failed"
  echo "受け付ける引数は --dry-run だけです: $*"
  exit 1
fi
if [ ! -f "$TARGET/test_test_yml.py" ]; then
  echo "前提確認: failed"
  echo "リポジトリの直下で実行してください（$TARGET/test_test_yml.py がありません）"
  exit 1
fi
if ! gh api "repos/$REPO/contents/.github/workflows/test.yml?ref=develop" --silent; then
  echo "前提確認: failed"
  echo "gh api repos/$REPO/contents/.github/workflows/test.yml?ref=develop"
  exit 1
fi
n=$(gh cache list --repo "$REPO" --ref refs/heads/develop --key "$KEY_PREFIX" --limit 1 --json key --jq 'length')
if [ "$n" = "0" ]; then
  echo "前提確認: failed"
  echo "develop のキャッシュがありません（反映作業「develop のキャッシュの作成」を先に実行してください）"
  exit 1
fi
echo "前提確認: ok"

# 計画（--dry-run もここを通る）
if [ "${1:-}" = "--dry-run" ]; then
  uv run --frozen pytest "$TARGET" --run-e2e --collect-only -q
  echo "workflow のテストの実行: changed（上のテストを本物の GitHub Actions で実行する）"
  exit 0
fi

# 適用
# メモリの最大値は、終了後の systemd の出力では実際の値にならないため、サービスの中で cgroup の memory.peak を参照する
# shellcheck disable=SC2016 # 単一引用符の中の変数は、サービスの中の bash が展開する
if ! systemd-run --user --wait --pipe --collect --same-dir -E PATH="$PATH" \
  -p MemoryMax="$MEMORY_MAX" -p MemorySwapMax=0 -p RuntimeMaxSec="$RUNTIME_MAX_SEC" \
  bash -c 'rc=0; uv run --frozen pytest "$1" --run-e2e -v --durations=0 || rc=$?; echo "memory.peak: $(cat "/sys/fs/cgroup$(cut -d: -f3 /proc/self/cgroup)/memory.peak") バイト"; exit $rc' _ "$TARGET"; then
  echo "workflow のテストの実行: failed"
  echo "uv run --frozen pytest $TARGET --run-e2e -v"
  exit 1
fi
echo "workflow のテストの実行: changed"
