# 型検査のベースラインと per-file-ignores に記録した既存の違反を減らす

## 概要

basedpyright のベースラインと ruff の `per-file-ignores` に記録した既存の違反を修正し、記録から除外する。

## 背景

[Issue #254](https://github.com/shuhei1101/rule-inject/issues/254) の要望。knowledge の規約『スタイル』（`python-core-style`）の「既存の違反はベースラインで減らす」は、記録した違反を修正して減らしていくことを求める。

- [#241](https://github.com/shuhei1101/rule-inject/issues/241)（作業 PR [#245](https://github.com/shuhei1101/rule-inject/pull/245)）でベースラインと `tests/` の `ANN401` の除外を入れ、[#252](https://github.com/shuhei1101/rule-inject/issues/252)（作業 PR [#253](https://github.com/shuhei1101/rule-inject/pull/253)）で `reportAny` などを追加して既存の違反を記録した。どちらも記録した違反を減らしていない
- [6e92d29](https://github.com/shuhei1101/rule-inject/commit/6e92d29) の `.basedpyright/baseline.json` の違反（`docs/pr/` を除く）は、`tests/` に約 1,790 件（`reportAny`・`reportExplicitAny` が大半）、`src/rule_inject`・`hooks/run.py` に約 170 件（`reportAny`・`reportUnknown*`・`reportPrivateUsage` など）
- `pyproject.toml` の `per-file-ignores` に、`tests/` の 23 ファイルの `ANN401` と、2 つの `conftest.py` の `C901` が残る

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（リポジトリ全体の検査の設定とテストを含む） |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
