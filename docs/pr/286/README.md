# 使い方を機能ごとの手順書に、リファレンスを設計書に置き換える

## 概要

開発ドキュメントサーバー（dev-docs）で Rule Inject を開いた人が、機能ごとの手順書で操作し、設計書で設定のキー・索引の書式・MCP ツールを調べられるようにする。

## 背景

[Issue #285](https://github.com/shuhei1101/rule-inject/issues/285) の要望。
knowledge の規約『開発ドキュメントのナビゲーション』に一致しない箇所のうち、[PR #284](https://github.com/shuhei1101/rule-inject/pull/284) がスコープ外とした 2 件に対応する。
同じ規約に対応した前例に、[alias-inject の PR #183](https://github.com/shuhei1101/alias-inject/pull/183) と [claude-balancer の PR #425](https://github.com/shuhei1101/claude-balancer/pull/425) がある。

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理・ページごとの移動先・公開サイトの扱い・変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | 手順書の配信と変換・設定の設計書・公開サイトの停止の計画書 |
| [MCP サーバー](./MCPサーバー.mark.md) | MCP ツールの設計書の計画書 |
| [反映作業](./反映作業/index.yaml) | GitHub Pages の配信の停止 |
