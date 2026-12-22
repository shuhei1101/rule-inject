# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/scenario/SC-122-14.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-14.yaml?rev=develop) | 既読の記録を削除する | 更新対象 |
| ドキュメント | [docs/interface/IF-122-9.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-9.py.yaml?rev=develop) | 既読の記録の削除（`delete_read_records`） | 更新対象 |
| ドキュメント | [docs/module/MOD-122-42.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-42.py.yaml?rev=develop) | 既読の記録のツールの処理（削除の対象の列挙） | 更新対象 |
| ドキュメント | [docs/interface/IF-122-8.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-8.py.yaml?rev=develop) | ルールの検索（確認しない記録） | 更新対象 |
| ドキュメント | [docs/interface/IF-122-10.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-10.py.yaml?rev=develop) | 既読の記録の確認（セッションの一覧から除くファイル） | 更新対象 |
| 実装 | [src/rule_inject/server/record_tools.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/record_tools.py) | 既読の記録と案内済みの記録を削除して、既読だったルールを返却する | 変更対象 |
| 実装 | [content/prompts/mcp/rule-inject/tools/delete-read-records.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/delete-read-records.yaml) | `delete_read_records` の description（削除する記録の列挙） | 変更対象 |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| `delete_read_records` | 既読の記録と一緒に、破棄の記録も削除し、次の案内を止める案内に戻す | 引数と応答のキーは変えない |
| 稼働中のサーバー | マージの後に `update_server` で develop の commit を取り込んで再起動する。クローンが既に最新なら、依存を同期して `restart_server` で再起動する。停止していれば、commit を取り込んで起動する | 反映作業『MCP サーバーの更新』 |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| 単一ユースケース設計 | `c95269e..77fcb38` | - |
| 単一ユースケース設計 | `77fcb38..3f20403` | レビューの指摘の修正 |
| データ設計 | `3f20403..e7c6d1a` | - |
| データ設計 | `e7c6d1a..3bac937` | レビューの指摘の修正 |
| インターフェース定義設計 | `3bac937..c976abf` | - |
| インターフェース定義設計 | `c976abf..6e8304a` | レビューの指摘の修正 |
| モジュール構成設計 | `6e8304a..0d6f6ec` | - |
| モジュール構成設計 | `0d6f6ec..3f34813` | レビューの指摘の修正 |
| データ設計・インターフェース定義設計 | `3f34813..ca6ada1` | ドキュメント修正のレビューの指摘の修正 |
| モジュール構成設計 | `ca6ada1..e293558` | 実装に合わせた処理の記述の修正 |
| インターフェース定義設計 | `e293558..4446a24` | レビューの提案の反映（破棄の記録が 10,000 行の正常系） |

## テスト結果

### 単体

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| `tests/unit/` | 全実行 | 変更 | ✓ | 716 テスト pass<br>`テスト結果/20261222111107_e293558_単体テスト.log`<br>lint: `テスト結果/20261222111910_e823d0a_lint.log`（違反なし） |

結合テストの実行範囲と結果は、計画書『プラグイン』の表にまとめて記載する。

### 反映作業のスクリプト

反映作業『MCP サーバーの更新』のスクリプトは、一時のフォルダの bare リポジトリ・クローンと、一時の systemd のユニット（ポート 18783）で次の経路を実行し、全て期待どおりに動いた。

| 経路 | 結果 |
| --- | --- |
| マージの前に、起動の途中で実行 | 応答を待って更新前と判定し、前提確認で `failed` |
| 稼働中・クローンが遅れている | `update_server` で更新し、確認が `ok`。再実行は `skipped` |
| 上の後に切り戻し | 作業 PR の直前の commit で起動し直した |
| 稼働中・クローンのみ最新 | `restart_server` で更新し、確認が `ok` |
| 上の後に切り戻し | 作業 PR の直前の commit で起動し直した |
| 停止中・クローンが遅れている | commit を取り込んで起動し、確認が `ok` |
| 停止中・サーバーの設定ファイルのみツールより新しい | 移し替えの確認で `failed`。設定を戻した後の再実行で起動した |
