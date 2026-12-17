# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| 実装 | [src/rule_inject/features/index/edit/service.py](https://github.com/shuhei1101/rule-inject/blob/6e92d29/src/rule_inject/features/index/edit/service.py)・[edit/_yaml.py](https://github.com/shuhei1101/rule-inject/blob/6e92d29/src/rule_inject/features/index/edit/_yaml.py) | 索引のエントリの編集 | `service.py` に `reportUnknown*` 58 件など 60 件。ruamel.yaml の round-trip の値から流れ込む |
| 実装 | [src/rule_inject/features/index/check/service.py](https://github.com/shuhei1101/rule-inject/blob/6e92d29/src/rule_inject/features/index/check/service.py)・[check/cli.py](https://github.com/shuhei1101/rule-inject/blob/6e92d29/src/rule_inject/features/index/check/cli.py) | 索引のチェックとエントリの検査のコマンド | `service.py` 9 件・`cli.py` 5 件 |
| 実装 | [src/rule_inject/server/prompts.py](https://github.com/shuhei1101/rule-inject/blob/6e92d29/src/rule_inject/server/prompts.py) | プロンプトファイルの読み込みと描画 | `reportUnknown*` 19 件など 20 件 |
| 実装 | [src/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/6e92d29/src/rule_inject/server)（`admin_tools.py`・`app.py`・`check_tools.py`・`clone.py`・`dev_docs.py`・`record_tools.py`） | ツールの本体・コンポジションルート・クローンの操作・project-index のクライアント | 各 1〜3 件。`check_tools.py`・`record_tools.py` に `reportPrivateUsage` |
| ドキュメント | [docs/module/MOD-122-12.py.yaml](https://github.com/shuhei1101/rule-inject/blob/6e92d29/docs/module/MOD-122-12.py.yaml)・[MOD-122-8.py.yaml](https://github.com/shuhei1101/rule-inject/blob/6e92d29/docs/module/MOD-122-8.py.yaml)・[MOD-122-64.py.yaml](https://github.com/shuhei1101/rule-inject/blob/6e92d29/docs/module/MOD-122-64.py.yaml)・[MOD-203-1.py.yaml](https://github.com/shuhei1101/rule-inject/blob/6e92d29/docs/module/MOD-203-1.py.yaml) | エントリの編集・索引のチェック・検査のコマンド・プロンプトのモジュール構成 | 値の型を新規に定義したら `data_models` に記載する |
| テスト | [tests/unit/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/6e92d29/tests/unit/rule_inject/server)・[tests/unit/rule_inject/features/index/](https://github.com/shuhei1101/rule-inject/tree/6e92d29/tests/unit/rule_inject/features/index) | ツール・索引の編集とチェックの単体テスト | `ANN401` の `per-file-ignores` の行の多くがこのフォルダにある |
| テスト | [tests/integration/server/](https://github.com/shuhei1101/rule-inject/tree/6e92d29/tests/integration/server) | MCP サーバーの結合テスト | 768 件。`conftest.py` と 7 ファイルに `ANN401` の `per-file-ignores` の行がある |

<!-- /table -->

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| エントリの編集の round-trip の値 | ruamel.yaml の `CommentedMap`・`CommentedSeq` から参照する値を、`isinstance` で絞るか値の型を定義して受け取る | 書き込む YAML の書式と、対象以外の行を変えないことは変えない |
| ツール・プロンプト・クローンの操作 | 流れ込む `Any` を、`object` で受けて絞るか値の型へ検証して受け取る | ツールの入力の Schema・応答の項目は変えない |
| 結合テストの補助 | MCP のクライアントの呼び出しの結果を受ける補助の関数・fixture に具体的な型を付ける | - |
| 方針の共通部分 | ベースライン・`per-file-ignores`・`reportPrivateUsage`・モジュール構成の設計書の扱いは [プラグイン](./プラグイン.mark.md) の変更方針と同じ | - |
| 既存機能への影響 | ツールの入出力・応答の形式・エラーの文面・終了コードは変えない | 既存の単体・結合テストが通ることで確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| モジュール構成設計 | `eb46233..1b9e9fc` | `project_settings`・`configured_config_path` の公開（MOD-122-43・MOD-122-38） |
| モジュール構成設計 | `4c298ad..0e13f30` | レビューの指摘の修正。MOD-122-36 の notes が指す `tools._config_path` を公開の名前にした |
| モジュール構成設計 | `92b89f7..ccd1ffe` | 実装の工程で判明した `shared/ruamel_yaml.py`（MOD-255-1）を呼ぶ側（MOD-122-11・MOD-122-12・MOD-122-8・MOD-122-64・MOD-203-1）の修正 |
| モジュール構成設計 | `6e7d9a7..b7d0267` | レビューの指摘の修正。MOD-255-1 の `test_dump_yaml_when_block_style` の期待値と、MOD-122-8 の `check_entry` の書き込みを `dump_yaml` にした |
| モジュール構成設計 | `b7d0267..34822ef` | 実装で追加した MOD-203-1 の非公開の `_part_texts`（`load_prompt` の複雑度を上限に収めるため）を記載した |

## テスト結果

単体・結合テストと lint は、リポジトリ全体を回した結果を [プラグイン](./プラグイン.mark.md) の `## テスト結果` に記載した（MCP サーバーのテストも含む）。
