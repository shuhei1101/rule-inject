# search_docs で複数のルールを 1 回で参照したとき、返ったルールを全て既読に記録する

## 概要

案内された複数のルールを 1 回の `search_docs` でまとめて参照したとき、返ったルールが全て既読に記録され、同じ案内で操作が止まり続けないようにする。

## 背景

[Issue #235](https://github.com/shuhei1101/rule-inject/issues/235) の要望。報告元は [shuhei1101/ai-monitor#3932](https://github.com/shuhei1101/ai-monitor/issues/3932)。

- 作業場所が配信元の外のとき、project-index は commit から文書を返すため `<document>` に `path`・`scope` が付かず、結果の文書による記録が働かない
- 索引の `read_tool` による記録は、呼び出しの引数が `read_tool.args` と JSON の値として等しいときだけ一致とする（配列は順まで比べる）。`filter.values` に ID を 2 件以上並べた呼び出しは、ID 1 件の `read_tool` に一致しない
- 同じセッションで、`.txt`・`.guided.txt` が消えて `.history.jsonl` だけが残ったことが 1 回あった（圧縮も `/clear` も無し）

## 計画書

| ファイル | 中身 |
| --- | --- |
| [要件](./要件.mark.md) | 要望の整理と変更箇所の由来 |
| [プラグイン](./プラグイン.mark.md) | プラグインの計画書 |
