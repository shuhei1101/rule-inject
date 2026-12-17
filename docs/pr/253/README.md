# 型検査の設定を knowledge の規約（Any の禁止・ベースラインの lock・Literal の網羅）にそろえる

## 概要

型検査と lint の設定を knowledge の規約にそろえ、ライブラリから流れ込む `Any`・理由の無い抑止・到達しないコード・bool の位置引数を、テスト実行方法の lint の層で止める。

## 背景

[Issue #252](https://github.com/shuhei1101/rule-inject/issues/252) の要望。knowledge の規約（[a777d2a](https://github.com/shuhei1101/knowledge/commit/a777d2ac850c9031a552cefba6325c6bc4e1116b)）で、型検査で止めるものと既存の違反の減らし方を決定した。

- `strict`・`reportExplicitAny`・`enableTypeIgnoreComments = false`・`--baselinemode=lock`・`.basedpyright/baseline.json` は [#241](https://github.com/shuhei1101/rule-inject/issues/241)（作業 PR [#245](https://github.com/shuhei1101/rule-inject/pull/245)）で導入済み
- `pyproject.toml` の `[tool.basedpyright]` に `reportAny`・`reportImplicitOverride`・`reportUnreachable` が無く（`strict` で有効にならない）、標準テンプレートが明示する `reportMissingTypeStubs`（`strict` で `error`）も記載が無い。ruff の `select` に `PGH003`・`FBT` が無い
- ベースラインに `reportMissingParameterType` 37 件・`reportUnknown*` 約 700 件が入っている。実装の工程で確認すると、`reportMissingParameterType` は全てマージ済みの作業 PR の反映作業・実測のスクリプト（`docs/pr/`）にあり、`reportUnknown*` も多くがそこにあった。テストの関数と fixture の引数は既に型を持っていた

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（リポジトリ全体の検査の設定を含む） |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
