# 索引のエントリ・設定のキーとツールの扱いを 1 か所の定義にまとめ、例外を RuleInjectError の階層にそろえる

## 概要

索引のエントリ・設定ファイルのキー、Claude Code のツールごとの扱いとフックの登録を、それぞれ 1 か所の定義から追加できるようにし、定義と実装の一致をテストで検知する。
ドメイン例外を `RuleInjectError` の単一の階層にそろえる。

## 背景

束の親 [Issue #243](https://github.com/shuhei1101/rule-inject/issues/243) の要望。子 Issue は [#239](https://github.com/shuhei1101/rule-inject/issues/239)・[#240](https://github.com/shuhei1101/rule-inject/issues/240)・[#242](https://github.com/shuhei1101/rule-inject/issues/242) で、いずれも [#237](https://github.com/shuhei1101/rule-inject/issues/237) の点検（[PR #238](https://github.com/shuhei1101/rule-inject/pull/238)）で見つけた。

- 索引のエントリのキーは schema・フックの読み込み・書き込みのキーの並びと書式・照合のエントリ・`list_rules` の応答に分かれ、設定ファイルのキーも読み込み・既定値・`reload_settings` の応答に分かれている。一致を確認するテストが無い
- Claude Code のツールの扱いは `hooks.json` の `matcher` と各フックの表・分岐に、フックの登録は `hooks.json`・`HOOKS`・`Component` に分かれ、一致を確認するテストが無い
- `server/prompts.py` の `PromptLoadError` と `features/migrate/types.py` の `SettingsNewerError` が `RuleInjectError` の階層の外にある

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
