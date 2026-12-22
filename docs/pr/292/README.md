# ランナーでのテスト実行が終了まで待機を再開するようにし、手順書のリンク切れとプラグイン更新手順を修正する

## 概要

テスト実行方法のランナーでの実行が、途中停止しても実行結果どおりに終わるようにする。
手順書の利用者が、project-index の案内先を開き、プラグイン本体を更新できるようにする。

## 背景

[Issue #291](https://github.com/shuhei1101/rule-inject/issues/291) の要望。次の 2 件をまとめて対応する。

- [Issue #290](https://github.com/shuhei1101/rule-inject/issues/290): `gh run watch` が GitHub API の一時的なエラーで停止すると、workflow が正常でも `run_runner` が終了コード 1 で終わる
- [Issue #289](https://github.com/shuhei1101/rule-inject/issues/289): project-index の旧ガイドが [project-index#432](https://github.com/shuhei1101/project-index/pull/432) で削除され、手順書のリンクが開けない。更新手順のコマンドは一覧のみを更新し、プラグイン本体を更新しない

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
