# project-index.yaml から、該当する文書が無い id: module の行を削除する

## 概要

`project-index.yaml` から、該当する文書が 0 件の種類 `module` の記載を削除する。

## 背景

[Issue #304](https://github.com/shuhei1101/rule-inject/issues/304) の要望。
モジュール構成の設計書は [PR #303](https://github.com/shuhei1101/rule-inject/pull/303) で全て削除したが、AI Monitor がこの行で適用する手順を判別していたため、行のみを維持していた。
[ai-monitor#4287](https://github.com/shuhei1101/ai-monitor/issues/4287) で判別の対象が `id: scenario` の行に変わり、この行は不要になった。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | 設定の変更の計画書 |
| [反映作業](./反映作業/index.yaml) | 端末の設定から種類 `module` を削除する作業 |
