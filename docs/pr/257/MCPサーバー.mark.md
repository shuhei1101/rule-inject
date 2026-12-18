# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| 実装 | [src/rule_inject/features/index/edit/service.py](https://github.com/shuhei1101/rule-inject/blob/4097e18/src/rule_inject/features/index/edit/service.py) | 索引のエントリの書き込みと削除 | `write_entry`（235 行・複雑度 12） |
| 実装 | [src/rule_inject/server/app.py](https://github.com/shuhei1101/rule-inject/blob/4097e18/src/rule_inject/server/app.py) | サーバーのコンポジションルート | `build_server`（50 行・15） |
| ドキュメント | [docs/module/MOD-122-12.py.yaml](https://github.com/shuhei1101/rule-inject/blob/4097e18/docs/module/MOD-122-12.py.yaml)・[MOD-122-37.py.yaml](https://github.com/shuhei1101/rule-inject/blob/4097e18/docs/module/MOD-122-37.py.yaml) | エントリの編集・コンポジションルートのモジュール構成 | 分けた補助の関数を `functions` に記載する |
| テスト | [tests/unit/rule_inject/features/index/edit/test_service.py](https://github.com/shuhei1101/rule-inject/blob/4097e18/tests/unit/rule_inject/features/index/edit/test_service.py)・[tests/unit/rule_inject/server/test_app.py](https://github.com/shuhei1101/rule-inject/blob/4097e18/tests/unit/rule_inject/server/test_app.py) | 単体テスト | 振る舞いを変えないことを既存のテストで確認する |
| テスト | [tests/integration/server/](https://github.com/shuhei1101/rule-inject/tree/4097e18/tests/integration/server) | MCP サーバーの結合テスト | 同上 |

<!-- /table -->

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| `write_entry` | 処理の手順のまとまり（読み込みと字下げの推定・位置とバージョンの確認とキーの置き換え・書き出しとチェック）ごとに非公開の補助の関数へ分ける | ロックの中で行う範囲と、書き込む YAML の書式・対象以外の行・エラーの文面は変えない |
| `build_server` | ツールの登録を、ツールの種類（索引を扱うツール・既読の記録のツール・サーバーを管理するツール）ごとの非公開の補助の関数へ分ける | ツールの名前・引数・入力の Schema・`description`・`annotations` と、接続時の instructions は変えない |
| 方針の共通部分 | `per-file-ignores`・モジュール構成の設計書の扱いは [プラグイン](./プラグイン.mark.md) の変更方針と同じ | - |
| 既存機能への影響 | ツールの入出力・応答の形式・エラーの文面は変えない | 既存の単体・結合テストが通ることで確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| モジュール構成設計 | `4097e18..a4191c6` | MOD-122-12・MOD-122-37 |

## テスト結果

単体・結合テストと lint は、リポジトリ全体を回した結果を [プラグイン](./プラグイン.mark.md) の `## テスト結果` に記載する（MCP サーバーのテストも含む）。
