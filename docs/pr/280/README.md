# 配信元 rule-inject の検索対象とメタデータを project-index の setup の推奨に合わせる

## 概要

配信元 rule-inject の検索対象を project-index の setup の推奨範囲（`**/*`）に合わせ、メタデータを現在の付け方で見直す。

## 背景

[Issue #195](https://github.com/shuhei1101/rule-inject/issues/195) の要望。
project-index の setup が推奨する検索範囲と、ファイルの中身を段階的に参照するメタデータの付け方が導入された（[shuhei1101/project-index#101](https://github.com/shuhei1101/project-index/issues/101)・[shuhei1101/project-index#102](https://github.com/shuhei1101/project-index/issues/102)）。
この配信元の `project-index.yaml` とメタデータは導入前の範囲と付け方のままで、直下の設定ファイルなどを検索できない。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
