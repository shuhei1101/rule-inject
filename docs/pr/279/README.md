# workflow の E2E テストが、gh の一時的な遅延で fail しないようにする

## 概要

workflow の E2E テストで、`gh` の操作が一時的に遅い場合も、テスト対象の結果のみで pass と fail が決まるようにする。

## 背景

[Issue #278](https://github.com/shuhei1101/rule-inject/issues/278) の要望。

- [PR #273](https://github.com/shuhei1101/rule-inject/pull/273) で追加した E2E テストの全件実行で、`gh run download` が待ちの上限（20 秒）を超え、1 件が fail した
- 対象の [workflow の実行](https://github.com/shuhei1101/rule-inject/actions/runs/50990388169)は成功しており、再実行すると pass した

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
