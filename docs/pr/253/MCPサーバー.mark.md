# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/module/MOD-122-37.py.yaml](https://github.com/shuhei1101/rule-inject/blob/b13334c/docs/module/MOD-122-37.py.yaml) | サーバーの `app.py` | ツールの関数の引数の記載方法が変わる場合に追随する |
| ドキュメント | [docs/module/MOD-122-38.py.yaml](https://github.com/shuhei1101/rule-inject/blob/b13334c/docs/module/MOD-122-38.py.yaml) | サーバーの `check_tools.py` | 非公開の関数の引数の記載方法が変わる場合に追随する |
| 実装 | [src/rule_inject/server/app.py](https://github.com/shuhei1101/rule-inject/blob/b13334c/src/rule_inject/server/app.py) | MCP のツールの登録 | `check_indexes` などのツールの関数が bool の引数（`include_global` など）を位置引数で受ける |
| 実装 | [src/rule_inject/server/check_tools.py](https://github.com/shuhei1101/rule-inject/blob/b13334c/src/rule_inject/server/check_tools.py) | 索引のチェックのツールの本体 | `_encode_scan_cursor`・`_decode_scan_cursor` が `include_global` を位置引数で受ける |
| テスト | [tests/unit/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/b13334c/tests/unit/rule_inject/server)・[tests/integration/server/](https://github.com/shuhei1101/rule-inject/tree/b13334c/tests/integration/server) | サーバーの単体・結合テスト | `test_check_tools.py` が `_encode_scan_cursor`・`_decode_scan_cursor` を bool の位置引数で呼ぶ |

<!-- /table -->

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| ツールの関数 | `app.py` のツールの関数の bool の引数をキーワード専用の引数にする | MCP のツールの入力の Schema（引数の名前・型・既定値）は変えない。変わらないことを `list_tools` の入力の Schema の比較で確認する |
| 非公開の関数 | `check_tools.py` の `_encode_scan_cursor`・`_decode_scan_cursor` の `include_global` をキーワード専用の引数にし、呼び出しをキーワード引数にする | - |
| モジュール構成 | `MOD-122-37`・`MOD-122-38` に記載した引数の記載方法が変わる場合だけ追随する | - |
| 既存機能への影響 | `check_indexes` の続きの位置（`cursor`）の文字列と応答は変えない | 既存の単体・結合テストが通ることで確認する |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| モジュール構成設計 | `c6a5504..6597709` | 実装の関連ドキュメントの修正で、bool の引数をキーワード専用にした記載に追随した |

## テスト結果

### 単体

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| `tests/unit/rule_inject/server/` | 全実行 | 変更 | ✓ | `tests/unit/` の全実行（681 テスト pass）に含む<br>`テスト結果/20261217232615_c6a5504_単体テスト.log` |

`build_server` の `list_tools` の入力の Schema を変更の前後で JSON に書き出して比べ、差分が無いことを確認した。

### 結合

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| `tests/integration/server/` | 全実行 | 実行のみ | ✓ | `tests/integration/` の全実行（225 テスト pass）に含む。サーバーを子プロセスで起動し、`mcp` のクライアントからキーワード専用にした `check_indexes`・`write_index_entry`・`delete_index_entry` を呼ぶ<br>`テスト結果/20261217233427_c0f0574_結合テスト.log` |

