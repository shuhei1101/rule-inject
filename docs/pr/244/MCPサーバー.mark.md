# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/interface/IF-122-2.py.yaml](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/interface/IF-122-2.py.yaml)・[IF-122-7](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/interface/IF-122-7.py.yaml)・[IF-122-12](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/interface/IF-122-12.py.yaml)・[IF-122-24](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/interface/IF-122-24.py.yaml) | エントリの書き込み・ルールの一覧・設定の再読込・索引のエントリの検査 | エントリ・設定のキーの説明。入出力は変えず、キーの定義の参照先を合わせる |
| ドキュメント | [docs/module/MOD-122-11.py.yaml](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-122-11.py.yaml)・[MOD-122-12](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-122-12.py.yaml) | エントリの編集の `_yaml.py`・`service.py` | `FLOW_LIST_KEYS`・`READ_TOOL_KEY_ORDER`・`READ_TOOL_JSON_KEYS`・`ENTRY_KEY_ORDER` |
| ドキュメント | [docs/module/MOD-122-43.py.yaml](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-122-43.py.yaml)・[MOD-122-44](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-122-44.py.yaml)・[MOD-122-36](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-122-36.py.yaml) | サーバーの `tools.py`・`types.py`・`admin_tools.py` | `_rule_entry`・`RuleEntry.read_by`・`read_tool` の `dict[str, Any]`・`ReloadSettingsResult` の詰め替え |
| ドキュメント | [docs/module/MOD-203-1.py.yaml](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/docs/module/MOD-203-1.py.yaml) | サーバーの `prompts.py` | `PromptLoadError(Exception)` を定める |
| 実装 | [src/rule_inject/features/index/check/index.schema.yaml](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/features/index/check/index.schema.yaml) | 索引のスキーマ | `entry` の `properties`。突き合わせのテストの対象 |
| 実装 | [src/rule_inject/features/index/edit/](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/features/index/edit/) | エントリの編集 | 書き込むキーの並びと書式 |
| 実装 | [src/rule_inject/server/tools.py](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/server/tools.py)・[types.py](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/server/types.py)・[admin_tools.py](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/server/admin_tools.py) | ツールの応答 | `list_rules`・`reload_settings` の応答 |
| 実装 | [src/rule_inject/server/prompts.py](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/server/prompts.py)・[__main__.py](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/src/rule_inject/server/__main__.py) | プロンプトファイルの読み込みとサーバーの起動 | `PromptLoadError` の定義と捕捉 |
| テスト | [tests/unit/rule_inject/server/](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/tests/unit/rule_inject/server/)・[tests/integration/](https://github.com/shuhei1101/rule-inject/blob/0642f1397d86cd98eaa159fc40b4d3602de80b03/tests/integration/) | 単体・結合テスト | `server.prompts` から `PromptLoadError` を import するテストを合わせる |

<!-- /table -->

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| 書き込みのキーの並びと書式 | `ENTRY_KEY_ORDER`・`FLOW_LIST_KEYS`・`READ_TOOL_KEY_ORDER`・`READ_TOOL_JSON_KEYS` を、プラグインの計画書のキーの定義から作る | 書き込んだ索引の内容は変えない |
| ツールの応答のエントリ | `_rule_entry` はエントリの `TypedDict` を受け、`RuleEntry.read_by`・`read_tool` をエントリの型に合わせたモデルにする | `list_rules` の応答の JSON は変えない |
| 設定の再読込の応答 | `ReloadSettingsResult` の項目と `admin_tools.py` の詰め替えを、設定のキーの定義から作る | `reload_settings` の応答の JSON は変えない |
| 例外 | `server/prompts.py` の `PromptLoadError` を削除し、`shared/errors.py` の `PromptLoadError` を送出・捕捉する | 描画の処理はフックと MCP サーバーで 2 つのまま |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| モジュール構成設計 | `88db8d0..06f3c02` | - |
| モジュール構成設計 | `999d1ef..c8bf03f` | レビューの指摘の修正 |

## テスト結果

### 単体

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| `tests/unit/` | 全実行 | 実行のみ | ✅ | 636 テスト pass<br>`テスト結果/20261208191414_238f528_単体テスト.log`<br>lint: `テスト結果/20261208191414_238f528_lint.log` |

### 結合テストの実行範囲

| 変更したファイル | 結果 | 実行する結合テスト | 結合テストが無いエントリーポイント |
| --- | --- | --- | --- |
| `src/rule_inject/server/__main__.py` | R7 | `tests/integration/server/test_server_start.py` | - |
| `src/rule_inject/server/admin_tools.py` | R7 | `tests/integration/server/test_reload_settings.py`・`tests/integration/server/test_get_server_status.py` | - |
| `src/rule_inject/server/prompts.py` | R7 | `tests/integration/server/test_server_start.py` | - |
| `src/rule_inject/server/tools.py` | R7 | `tests/integration/server/test_list_rules.py`・`tests/integration/server/test_search_rules.py` | - |
| `src/rule_inject/server/types.py` | R7 | `tests/integration/server/` | - |
| `tests/integration/server/test_get_server_status.py` | R2 | `tests/integration/server/test_get_server_status.py` | - |

設定ファイル・索引の読み取りの実行範囲と理由は [プラグイン](./プラグイン.mark.md) の `### 結合テストの実行範囲` に記載した。

### 結合

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| `tests/integration/` | 全実行 | 実行のみ | ✅ | 212 テスト pass（プラグインの範囲を含む）<br>`テスト結果/20261208192404_239506b_結合テスト.log` |
| `tests/integration/server/test_get_server_status.py` | `test_normal_when_not_git_clone` | 変更 | ✅ | develop でも fail していた。テストのクローンにプロンプトファイルが無く `build_server` が `PromptLoadError` を送出するため、クローンへ `content/prompts` を複製した |
