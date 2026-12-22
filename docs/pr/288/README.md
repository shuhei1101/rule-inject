# workflow の E2E テストの完了待ちの確認間隔を 30 秒にし、GitHub API の消費を抑える

## 概要

workflow の E2E テストの完了待ちが、全リポジトリ・全エージェントで共有する GitHub API の利用上限を圧迫しないようにする。

## 背景

[Issue #287](https://github.com/shuhei1101/rule-inject/issues/287) の要望。

- 共有の利用上限（1 時間 5,000 回）を 2026-12-22 に使い切り、AI Monitor のモニターが停止した
- テスト手順書のコマンドは [ceb0dbf](https://github.com/shuhei1101/rule-inject/commit/ceb0dbf) で `--interval 30` に修正済みで、E2E テストのコードが 3 秒間隔のまま残っている

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
