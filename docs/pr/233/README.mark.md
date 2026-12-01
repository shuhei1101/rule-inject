# 配信元の設定で PR ドキュメント（docs/pr/**）を配信する

## 概要

作業 PR の本文の PR ドキュメント・進捗のリンクを、dev-docs の画面で開けるようにする。

## 背景

[#232](https://github.com/shuhei1101/rule-inject/issues/232) の要望。配信元の設定（`project-index.yaml`）に `docs/pr/` を配信する行が無く、PR ドキュメントのリンクは GitHub のファイルになっている。
[shuhei1101/ai-monitor#3880](https://github.com/shuhei1101/ai-monitor/pull/3880) のスコープ外から切り出した。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理 |
| [画面の確認](./画面の確認.mark.md) | 配信の設定の画面の確認とテスト結果 |
