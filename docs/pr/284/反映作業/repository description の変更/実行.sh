#!/bin/sh
set -eu

REPO=shuhei1101/rule-inject
NEW="Claude Code がファイルを触る前に、そのファイルに該当する未読のルールだけを案内し、ルールの読み忘れを防ぐプラグイン。"

# 再試行の値（規約『資源値の決め方』のリトライ・入れ子の待ち）
# 外側の待ち: コマンドの待ちの上限 300 秒。内側の合計の 50% を余裕にするため、内側の合計は 300 / 1.5 = 200 秒以内
# 1 回の打ち切り: GitHub REST API が処理を打ち切る 10 秒（公開仕様）+ 余裕 50% = 15 秒
# 要求の回数: 前提確認の読み取り 3 + 書き込み 3 + 再試行の前の再判定 2 = 8 回で、15 × 8 = 120 秒
# 再試行の間隔: 2 秒・4 秒にジッター（1 秒未満）を加え、読み取りと書き込みで (3 + 5) × 2 = 16 秒以内
# レートリミットの待ち: 200 - 120 - 16 = 64 秒を合計の上限にする
ATTEMPTS=3
REQUEST_TIMEOUT=15
RATE_LIMIT_BUDGET=64

# 1 回だけ要求し、STATUS（HTTP の状態。応答が無ければ空）・HEADERS・BODY を設定する
request() {
  RC=0
  OUT=$(timeout -s KILL "$REQUEST_TIMEOUT" gh api -i "repos/$REPO" --jq '.description // ""' "$@" 2>&1) || RC=$?
  OUT=$(printf '%s\n' "$OUT" | tr -d '\r')
  STATUS=$(printf '%s\n' "$OUT" | sed -n '1s/^HTTP\/[0-9.]* \([0-9][0-9][0-9]\).*/\1/p')
  HEADERS=$(printf '%s\n' "$OUT" | sed '/^$/q')
  BODY=$(printf '%s\n' "$OUT" | sed '1,/^$/d')
  [ "$RC" -eq 0 ]
}

header() {
  printf '%s\n' "$HEADERS" | sed -n "s/^$1: *//Ip" | head -n 1
}

# 失敗した要求を再試行してよければ待って 0 を返し、してはいけなければ REASON を設定して 1 を返す
wait_for_retry() {
  if [ "$1" -ge "$ATTEMPTS" ]; then
    REASON="$ATTEMPTS 回失敗しました"
    return 1
  fi
  case "$STATUS" in
    403 | 429)
      WAIT=$(header retry-after)
      if [ -z "$WAIT" ] && [ "$(header x-ratelimit-remaining)" = 0 ]; then
        WAIT=$(($(header x-ratelimit-reset) - $(date +%s) + 1))
        [ "$WAIT" -ge 1 ] || WAIT=1
      fi
      if [ -z "$WAIT" ]; then
        REASON="再試行の対象でない応答です"
        return 1
      fi
      if [ "$WAIT" -gt "$RATE_LIMIT_BUDGET" ]; then
        REASON="レートリミットの回復の時刻: $(date -d "+$WAIT seconds" '+%Y-%m-%d %H:%M:%S %z')（待ちの上限を超えるため待たない）"
        return 1
      fi
      RATE_LIMIT_BUDGET=$((RATE_LIMIT_BUDGET - WAIT))
      sleep "$WAIT"
      ;;
    5??)
      backoff "$1"
      ;;
    "")
      # 終了コード 4 は gh の未認証
      if [ "$RC" -eq 4 ]; then
        REASON="gh が未認証です"
        return 1
      fi
      backoff "$1"
      ;;
    *)
      REASON="再試行の対象でない応答です"
      return 1
      ;;
  esac
}

backoff() {
  JITTER=$(($(od -An -N2 -tu2 /dev/urandom) % 1000))
  sleep "$(printf '%d.%03d' $((1 << $1)) "$JITTER")"
}

fail() {
  echo "$1: failed"
  echo "$2"
  echo "$REASON（終了コード $RC）"
  echo "$OUT"
  exit 1
}

# 前提確認
if [ $# -gt 1 ] || { [ $# -eq 1 ] && [ "$1" != "--dry-run" ]; }; then
  echo "前提確認: failed"
  exit 1
fi
if ! grep -qxF "$NEW" README.md; then
  echo "前提確認: failed"
  echo "README.md に一言「$NEW」がありません"
  exit 1
fi
N=1
while ! request; do
  wait_for_retry "$N" || fail "前提確認" "gh api -i repos/$REPO"
  N=$((N + 1))
done
CURRENT=$BODY
echo "前提確認: ok"

# 計画（--dry-run もここを通る）
if [ "$CURRENT" = "$NEW" ]; then
  echo "repository description の変更: skipped"
  exit 0
fi
echo "--- repository description（$REPO）"
echo "+++ repository description（$REPO）"
echo "-$CURRENT"
echo "+$NEW"
if [ "${1:-}" = "--dry-run" ]; then
  echo "repository description の変更: changed"
  exit 0
fi

# 適用（再試行の前に、前の書き込みが適用済みかを再判定する）
N=1
while :; do
  if [ "$N" -eq 1 ]; then
    if request -X PATCH -f description="$NEW"; then break; fi
  elif request; then
    if [ "$BODY" = "$NEW" ]; then break; fi
    if request -X PATCH -f description="$NEW"; then break; fi
  fi
  wait_for_retry "$N" || fail "repository description の変更" "gh api -i repos/$REPO -X PATCH -f description=\"$NEW\""
  N=$((N + 1))
done
echo "repository description の変更: changed"
