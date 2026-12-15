# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/scenario/SC-122-12.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/scenario/SC-122-12.yaml) | 操作に該当するルールを検索する | 除外の条件にヒットした呼び出しの流れを追加する |
| ドキュメント | [docs/scenario/SC-122-19.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/scenario/SC-122-19.yaml) | 索引のエントリを編集する | 除外の条件を書き込む流れを追加する |
| ドキュメント | [docs/interface/IF-122-8.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/interface/IF-122-8.py.yaml) | ルールの検索 | ヒットする条件に除外の条件を追加する |
| ドキュメント | [docs/interface/IF-122-2.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/interface/IF-122-2.py.yaml) | エントリの書き込み | 書き込めるキーに除外の条件を追加する |
| ドキュメント | [docs/interface/IF-122-11.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/interface/IF-122-11.py.yaml) | 索引のチェック | 除外の条件の書式の違反を追加する |
| ドキュメント | [docs/interface/IF-122-24.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/interface/IF-122-24.py.yaml) | 索引のエントリの検査 | `write_index_entry` と同じ判定に追従する |
| ドキュメント | [docs/interface/IF-122-7.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/interface/IF-122-7.py.yaml) | ルールの一覧 | `entries[]` に除外の条件を追加する |
| ドキュメント | [docs/module/MOD-122-8.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/module/MOD-122-8.py.yaml) | MCP サーバー / 索引のチェック / service.py | スキーマのチェックに追従する |
| ドキュメント | [docs/module/MOD-122-12.py.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/docs/module/MOD-122-12.py.yaml) | MCP サーバー / エントリの編集 / service.py | 書き込むキーに追従する |
| 実装 | [src/rule_inject/features/index/check/index.schema.yaml](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/src/rule_inject/features/index/check/index.schema.yaml) | 索引の JSON Schema | 除外の条件のキーを追加する |
| 実装 | [src/rule_inject/features/index/edit/service.py](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/src/rule_inject/features/index/edit/service.py) | エントリの書き込み・削除 | `ENTRY_KEY_SPECS` から書き込むキーが決定する |
| 実装 | [src/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/e0622edac4e5fa1c3ad95386d21ad820ca09b019/src/rule_inject/server) | ツールの本体と応答の型 | `list_rules`・`search_rules` の応答のエントリに追従する |
| テスト | [tests/unit/rule_inject/features/index/check/test_service.py](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/tests/unit/rule_inject/features/index/check/test_service.py) | スキーマのチェックの単体テスト | 除外の条件の違反のケースを追加する |
| テスト | [tests/integration/server/test_write_index_entry.py](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/tests/integration/server/test_write_index_entry.py) | `write_index_entry` の結合テスト | 除外の条件を書き込むケースを追加する |
| テスト | [tests/integration/server/test_check_indexes.py](https://github.com/shuhei1101/rule-inject/blob/e0622edac4e5fa1c3ad95386d21ad820ca09b019/tests/integration/server/test_check_indexes.py) | `check_indexes` の結合テスト | 除外の条件の違反を返却するケースを追加する |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| スキーマ | 除外の条件のキーを `args` と同じ型でスキーマに追加する | - |
| エントリの書き込み | `write_index_entry` の `entry` で除外の条件のキーを書き込める | `ENTRY_KEY_SPECS` に追加すれば書き込みに反映される |
| 一覧・検索 | `list_rules` の `entries[]` に除外の条件を追加し、`search_rules` はプラグインと同じ照合で除外する | - |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| 単一ユースケース設計 | `e0622ed..4df79ea` | SC-122-12・SC-122-19・SC-122-9 |
| 単一ユースケース設計 | `4df79ea..0c4713b` | レビューの指摘の修正（要件の配列の値の照合（シナリオの変更なし）） |
| インターフェース定義設計 | `0c4713b..42e2a5a` | IF-122-8・IF-122-2・IF-122-7・IF-122-11 |
| モジュール構成設計 | `42e2a5a..ecaba75` | MOD-122-11・MOD-122-44・MOD-122-9・MOD-122-10・MOD-122-54・MOD-122-8 |

## テスト結果

### 単体

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/unit/rule_inject/features/index/check/test_tags.py](https://github.com/shuhei1101/rule-inject/blob/ca96612d112a5334265c74a77a473a6f805043db/tests/unit/rule_inject/features/index/check/test_tags.py) | 全実行 | 変更 | ✅ | 5 テスト pass（除外の条件のタグのパターンを追加）<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |
| [tests/unit/rule_inject/features/index/check/test_service.py](https://github.com/shuhei1101/rule-inject/blob/ca96612d112a5334265c74a77a473a6f805043db/tests/unit/rule_inject/features/index/check/test_service.py) | 全実行 | 変更 | ✅ | 19 テスト pass（`test_load_validator` の索引に `exclude_args` を追加）<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |
| [tests/unit/rule_inject/features/index/edit/test_yaml.py](https://github.com/shuhei1101/rule-inject/blob/ca96612d112a5334265c74a77a473a6f805043db/tests/unit/rule_inject/features/index/edit/test_yaml.py) | 全実行 | 変更 | ✅ | 4 テスト pass<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |
| [tests/unit/rule_inject/server/test_tools.py](https://github.com/shuhei1101/rule-inject/blob/ca96612d112a5334265c74a77a473a6f805043db/tests/unit/rule_inject/server/test_tools.py) | 全実行 | 変更 | ✅ | 15 テスト pass（`test_list_rules_when_every_entry_key` の索引と確認に `exclude_args` を追加）<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |
| [tests/unit/rule_inject/server/test_format.py](https://github.com/shuhei1101/rule-inject/blob/ca96612d112a5334265c74a77a473a6f805043db/tests/unit/rule_inject/server/test_format.py) | 全実行 | 変更 | ✅ | 4 テスト pass<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |
| `tests/unit/` の残り | 全実行 | 実行のみ | ✅ | 全体で 681 テスト pass<br>`テスト結果/20261215205723_ca96612_単体テスト.log` |

`test_to_yaml_value_when_every_entry_key` のデータと、`test_format.py` の `RuleEntry` のデータに `exclude_args` を追加した（設計書 MOD-122-11 の条件が `ENTRY_KEYS` の全てのキーを書き出すことと、MOD-122-44 の `RuleEntry.exclude_args` が必須の項目のため）。

### 結合テストの実行範囲

結合テストの層は TL-2 の 1 つで、表は [プラグイン.mark.md](./プラグイン.mark.md) の `### 結合テストの実行範囲` に MCP サーバーの変更したファイルも含めて記載した。

### 結合

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/integration/server/test_search_rules.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_search_rules.py) | 全実行 | 変更 | ✅ | 7 テスト pass（`test_normal_when_tool_args_excluded` を追加）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |
| [tests/integration/server/test_list_rules.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_list_rules.py) | 全実行 | 変更 | ✅ | 8 テスト pass（`test_normal_when_entry_has_exclude_args` を追加）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |
| [tests/integration/server/test_check_indexes.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_check_indexes.py) | 全実行 | 変更 | ✅ | 18 テスト pass（`test_normal_when_exclude_args_tag_unused` を追加）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |
| [tests/integration/server/test_write_index_entry.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_write_index_entry.py) | 全実行 | 変更 | ✅ | 17 テスト pass（`test_normal_when_exclude_args_written` を追加）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |
| [tests/integration/server/test_delete_index_entry.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_delete_index_entry.py) | 全実行 | 実行のみ | ✅ | 11 テスト pass（索引の書き込みの回帰確認）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |
| [tests/integration/server/test_validate_entry.py](https://github.com/shuhei1101/rule-inject/blob/7b671b7987c58108704f1b9b07a6301b0db00181/tests/integration/server/test_validate_entry.py) | 全実行 | 実行のみ | ✅ | 10 テスト pass（`index_text` と索引の検査の回帰確認）<br>`テスト結果/20261215212247_7b671b7_結合テスト.log` |


ドキュメント修正（公開ドキュメント `docs/guide/` の 3 ページ）には、規約『V字モデル』の対応表で関係する単体・結合テストが無い（テストの対象にならない利用者向けの説明のため）。
