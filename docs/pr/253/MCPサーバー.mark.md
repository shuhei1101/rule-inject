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
