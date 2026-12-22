# 設計書のスキーマの参照を最新のタグへ上げて設計書を合わせ、#102 の反映作業を修正して実行する

## 概要

設計書のスキーマの参照を knowledge の最新のタグへ上げて設計書を今の書式に合わせ、保留していた [#102](https://github.com/shuhei1101/rule-inject/pull/102) の反映作業を修正して実行する。

## 背景

[Issue #266](https://github.com/shuhei1101/rule-inject/issues/266) の要望で、次の 2 件をまとめて対応する。

- [#264](https://github.com/shuhei1101/rule-inject/issues/264): 書き込みの検査に使用するスキーマが古く、今の規約どおりの記載が拒否される
- [#261](https://github.com/shuhei1101/rule-inject/issues/261): 反映作業のスクリプトが project-index への移行と依頼先の現状に追従しておらず、実行を保留した

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（配信元の設定・索引・反映作業を含む） |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
