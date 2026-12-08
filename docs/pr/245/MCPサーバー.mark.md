# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/module/MOD-122-44.py.yaml](https://github.com/shuhei1101/rule-inject/blob/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/docs/module/MOD-122-44.py.yaml) | サーバーの `types.py` | `check_indexes` の応答の `missing_rules`・`skipped_entries`・`unmatched_paths`・`unused_tag_patterns` が `list[dict[str, Any]]` |
| ドキュメント | [MOD-122-43](https://github.com/shuhei1101/rule-inject/blob/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/docs/module/MOD-122-43.py.yaml)・[MOD-122-40](https://github.com/shuhei1101/rule-inject/blob/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/docs/module/MOD-122-40.py.yaml)・[MOD-122-11](https://github.com/shuhei1101/rule-inject/blob/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/docs/module/MOD-122-11.py.yaml)・[MOD-122-12](https://github.com/shuhei1101/rule-inject/blob/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/docs/module/MOD-122-12.py.yaml) | サーバーの `tools.py`・`control.py`、エントリの編集の `_yaml.py`・`service.py` | 引数・戻り値の `Any` |
| 実装 | [src/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/src/rule_inject/server) | MCP サーバー | `types.py`・`_format.py`・`tools.py`・`control.py`・`check_tools.py`・`app.py` などに `Any` が残る |
| 実装 | [src/rule_inject/features/index/edit/](https://github.com/shuhei1101/rule-inject/tree/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/src/rule_inject/features/index/edit) | エントリの編集 | ruamel.yaml の読み込み結果の `Any` |
| テスト | [tests/integration/server/](https://github.com/shuhei1101/rule-inject/tree/d2bd7d22d13629a5ef97781078dbf304b32aeb9d/tests/integration/server) | MCP サーバーの結合テスト | ツールの応答が変わらないことを確認する |

<!-- /table -->

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| `check_indexes` の応答 | `missing_rules`・`skipped_entries`・`unmatched_paths`・`unused_tag_patterns` の要素を pydantic のモデルにし、キーと値は今の応答のまま変えない | キーはインターフェース定義『索引のチェック』の説明に合わせる |
| ツールの本体と応答の組み立て | 引数・戻り値の `Any` を応答のモデルか JSON の値の型にする | - |
| YAML の読み込み結果 | ruamel.yaml が返却する値は `object` で受け、読み込んだ直後の `isinstance` で絞る | - |
| 既存機能への影響 | MCP のツールの入出力と、エントリの書き込みの書式を変えない | 既存の単体・結合テストが変更なしで通ることで確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| モジュール構成設計 | `d2bd7d2..5f79c6c` | - |
| モジュール構成設計（レビュー指摘への対応） | `5f79c6c..a2b3267` | `search_rules`・`write_index_entry` の公開する入力の Schema の固定（MOD-122-37） |
| フォルダ構成（マージ前の設計書の検証） | `a2b3267..c2e6622` | `.basedpyright/baseline.json` のエントリの追加（LAY-173-1） |
