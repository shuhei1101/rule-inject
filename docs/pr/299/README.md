# IF-122-24 の project-index 設定キー名を `timeouts.script_sec` に更新する

## 概要

索引のエントリの検査のインターフェース定義にある project-index の旧設定キー名を、現在のキー名に更新する。

## 背景

[Issue #298](https://github.com/shuhei1101/rule-inject/issues/298) の要望。[project-index#461](https://github.com/shuhei1101/project-index/pull/461) で、端末設定の `script_timeout_sec` が `timeouts.script_sec` に移った。
既定値は 30 秒のまま変わらない。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [MCP サーバー](./MCP%20サーバー.mark.md) | 索引のエントリの検査の計画書 |
