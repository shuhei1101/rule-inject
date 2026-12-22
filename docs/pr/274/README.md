# 索引のエントリの直コミットの方式を決め、write_index_entry・delete_index_entry の説明に反映する

## 概要

索引のエントリを、既定のブランチへのコミットとプッシュまで 1 回の呼び出しで書き込む方式を決め、利用者と Claude Code がその方式を選べるようにする。

## 背景

[Issue #197](https://github.com/shuhei1101/rule-inject/issues/197) の要望。[project-index#210](https://github.com/shuhei1101/project-index/pull/210) で `write_docs`・`delete_docs` に直コミットが追加され、rule-inject の索引への適用は別に検討すると決めていた。

- `write_index_entry`・`delete_index_entry` は索引のファイルのみを書き換え、コミットとプッシュは呼び出し元が行う
- 起票の後に、索引を project-index の文書として配信し、`write_docs` の書き込みを `write_index_entry` と同じ判定で検査する仕組み（[#213](https://github.com/shuhei1101/rule-inject/pull/213)・[#217](https://github.com/shuhei1101/rule-inject/pull/217)）が追加された

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と、直コミットに必要な設定 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
