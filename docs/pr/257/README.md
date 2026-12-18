# per-file-ignores に記録した src/ の C901 を、関数を分けて解消する

## 概要

`pyproject.toml` の `per-file-ignores` に記録した `src/` の 5 ファイルの `C901`（複雑度）を、関数を分けて解消し、記録から除外する。

## 背景

[Issue #256](https://github.com/shuhei1101/rule-inject/issues/256) の要望。knowledge の規約『スタイル』（`python-core-style`）の `any-detection-02` は、記録した既存の違反を修正して減らしていくことを求める。

- [#241](https://github.com/shuhei1101/rule-inject/issues/241)（作業 PR [#245](https://github.com/shuhei1101/rule-inject/pull/245)）の [9cdc2bc](https://github.com/shuhei1101/rule-inject/commit/9cdc2bc) で、5 ファイルの `C901` を既存の違反として記録した
- [#254](https://github.com/shuhei1101/rule-inject/issues/254)（作業 PR [#255](https://github.com/shuhei1101/rule-inject/pull/255)）は `tests/` の `ANN401` と `conftest.py` の `C901` を減らし、`src/` の `C901` をスコープ外にした
- 5 行を除いた設定で `ruff check --select C901 src` を実行すると、6 関数が上限の 10 を超える（`_protect_literals` 11・`extract_read_paths` 12・`write_entry` 12・`guide_rules` 12・`search_guide` 14・`build_server` 15）

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（リポジトリ全体の検査の設定とテストを含む） |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
