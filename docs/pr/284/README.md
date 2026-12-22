# 設計書にタグを付けてタグ検索で参照できるようにし、開発ドキュメントのタブを規約の構成に合わせる

## 概要

開発者とエージェントが、rule-inject の設計書を project-index のタグ検索で参照でき、開発ドキュメントの画面で規約の構成どおりのタブから文書を開けるようになる。

## 背景

[Issue #283](https://github.com/shuhei1101/rule-inject/issues/283) の要望。次の 2 件をまとめて対応する。

| Issue | 現状 |
| --- | --- |
| [#282](https://github.com/shuhei1101/rule-inject/issues/282) | YAML の設計書のうち 136 件がタグを持たず、`project-index.yaml` にもタグの対応が無いため、タグ検索で参照できない |
| [#277](https://github.com/shuhei1101/rule-inject/issues/277) | タブが 7 つあり、「コード」「用語集」が規約『開発ドキュメントのナビゲーション』の構成に無い |

どちらも [PR #280](https://github.com/shuhei1101/rule-inject/pull/280) で見直した `project-index.yaml` を変更する。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの設計書・配信元の設定・README の計画書 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの設計書の計画書 |
