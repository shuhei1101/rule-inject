# Bash のコマンドで照合するルール案内を追加し、MCP サーバーの再起動待ち・モジュール構成の設計書名・rules.yaml のエントリを修正する

## 概要

Bash のコマンドの内容でルールを案内できるようにし、クライアントが接続中でも MCP サーバーがすぐに再起動するようにする。
あわせて、モジュール構成の設計書名と `rules.yaml` のエントリを今の規約に合わせる。

## 背景

[Issue #271](https://github.com/shuhei1101/rule-inject/issues/271) の要望で、次の 4 件をまとめて対応する。

- [#262](https://github.com/shuhei1101/rule-inject/issues/262): `gh issue create` を直接実行する前に起票の決まりを案内できず、計画に入らない Issue が残る
- [#265](https://github.com/shuhei1101/rule-inject/issues/265): 接続中のクライアントがあると、再起動が停止の待ちの上限（356 秒）まで終わらない
- [#269](https://github.com/shuhei1101/rule-inject/issues/269): モジュール構成の設計書の `title` が、スキーマの決まりに反する前置きを持つ
- [#268](https://github.com/shuhei1101/rule-inject/issues/268): `rules.yaml` に、引数が不足したエントリと knowledge の索引と重複するエントリがある

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書（索引の照合・ルール案内・配信元の設定・ルール索引を含む） |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP サーバーの計画書（索引のチェック・ルールの検索・再起動・反映作業を含む） |
