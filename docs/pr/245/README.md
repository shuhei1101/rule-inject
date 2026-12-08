# Any を lint と型検査で止め、フックの入出力とツールの応答に型を付ける

## 概要

理由のコメントの無い `Any` を新規に記載すると lint か型検査で止まるようにし、既にある `Any` をフックの入出力と MCP のツールの応答から型の付いた値へ置き換える。

## 背景

[Issue #241](https://github.com/shuhei1101/rule-inject/issues/241) の要望。[#237](https://github.com/shuhei1101/rule-inject/issues/237) の点検（[PR #238](https://github.com/shuhei1101/rule-inject/pull/238)）で見つけた。

- knowledge の規約『型ヒント』は `Any` を最終手段（理由をコメントで残す）と定めるが、`src/` には理由のコメントの無い `Any` が多く残っている。索引のエントリとツールの入力・結果の型は [#239](https://github.com/shuhei1101/rule-inject/issues/239)・[#240](https://github.com/shuhei1101/rule-inject/issues/240)（作業 PR [#244](https://github.com/shuhei1101/rule-inject/pull/244)）で付けた
- `pyproject.toml` に `Any` を止める設定が無く、ruff の `select`・型検査器・import-linter の independence が knowledge の規約『pyproject.toml 標準テンプレート』『スタイル』とずれている

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書 |
