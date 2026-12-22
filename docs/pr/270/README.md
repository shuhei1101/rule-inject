# マージ済みの反映作業のスクリプトを lint・整形・型検査の対象から除外し、後続の作業 PR で書き換わらないようにする

## 概要

マージ済みの作業 PR の反映作業のスクリプトを lint・整形・型検査の対象から除外し、未実行のまま残るスクリプトが後続の作業 PR で書き換わらないようにする。

## 背景

[Issue #259](https://github.com/shuhei1101/rule-inject/issues/259) の不具合。[Sprint v0.3.0 の区切り](https://github.com/shuhei1101/rule-inject/issues/258)で [#180](https://github.com/shuhei1101/rule-inject/pull/180) の反映作業を実行したところ、レビュー後に `実行.py` が書き換わっていたため照合で停止した。

- 書き換えたのは [#245](https://github.com/shuhei1101/rule-inject/pull/245) の lint の修正（[9cdc2bc](https://github.com/shuhei1101/rule-inject/commit/9cdc2bcbea840b97274381f57e789eb25005ca22)）
- `pyproject.toml` は `docs/pr/**` を「マージ済みの作業の記録で再実行しない」と扱うが、時期が `master へ入った後` の作業は、マージ後も区切りまで未実行で残る

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（リポジトリ全体の検査の設定を含む） |
