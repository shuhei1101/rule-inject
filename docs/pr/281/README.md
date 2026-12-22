# 索引のエントリの新規作成の直コミットを、設計書・ツールの説明文・公開ドキュメントへ反映する

## 概要

利用者と Claude Code が、索引のエントリの新規作成も、書き換え・削除と同じく既定のブランチへのコミットとプッシュまで 1 回の呼び出しで実行できることを参照できるようにする。

## 背景

[Issue #276](https://github.com/shuhei1101/rule-inject/issues/276) の要望。
[PR #274](https://github.com/shuhei1101/rule-inject/pull/274) は、`write_docs` の `create` がエントリを追加できなかったため、直コミットの案内を書き換えと削除に限定した。
[project-index#402](https://github.com/shuhei1101/project-index/issues/402) の完了で、`create` もエントリを追加できるようになった。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理・着手時の確認・変更箇所の由来 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
