# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/scenario/SC-122-3.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-3.yaml?rev=develop) | MCP サーバーを再起動する | 更新対象 |
| ドキュメント | [docs/scenario/SC-122-9.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-9.yaml?rev=develop) | 有効なルールの一覧を確認する | 更新対象 |
| ドキュメント | [docs/scenario/SC-122-12.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-12.yaml?rev=develop) | 操作に該当するルールを検索する | 更新対象 |
| ドキュメント | [docs/scenario/SC-122-19.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-19.yaml?rev=develop) | 索引のエントリを編集する | 更新対象 |
| ドキュメント | [docs/scenario/SC-122-20.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-20.yaml?rev=develop) | 索引をチェックする | 更新対象 |
| ドキュメント | [docs/scenario/SC-122-26.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-26.yaml?rev=develop) | 書き込みの検査で索引のエントリを検査する | 更新対象 |
| ドキュメント | [docs/interface/IF-122-2.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-2.py.yaml?rev=develop) | エントリの書き込み | 更新対象 |
| ドキュメント | [docs/interface/IF-122-3.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-3.py.yaml?rev=develop) | サーバーの再起動（停止の待ち） | 更新対象 |
| ドキュメント | [docs/interface/IF-122-7.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-7.py.yaml?rev=develop) | ルールの一覧 | 更新対象 |
| ドキュメント | [docs/interface/IF-122-8.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-8.py.yaml?rev=develop) | ルールの検索 | 更新対象 |
| ドキュメント | [docs/interface/IF-122-11.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-11.py.yaml?rev=develop) | 索引のチェック | 更新対象 |
| ドキュメント | [docs/interface/IF-122-24.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-24.py.yaml?rev=develop) | 索引のエントリの検査 | 更新対象 |
| ドキュメント | [docs/nonfunctional/NFR-122-1.yaml](https://docs.shuhdev.com/rule-inject/docs/nonfunctional/NFR-122-1.yaml?rev=develop) | 停止の待ち（356 秒）と、閉じた後の接続の待ち（3 秒） | 更新対象（値は変えない） |
| ドキュメント | [docs/library/LIB-122-3.yaml](https://docs.shuhdev.com/rule-inject/docs/library/LIB-122-3.yaml?rev=develop) | MCP の Python SDK | 更新対象（`Mcp-Method` ヘッダーと購読のストリーム） |
| ドキュメント | [docs/module/MOD-122-8.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-8.py.yaml?rev=develop) | 索引のチェック | 更新対象 |
| ドキュメント | [docs/module/MOD-122-11.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-11.py.yaml?rev=develop) | エントリの書き込みの書式 | 更新対象 |
| ドキュメント | [docs/module/MOD-122-40.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-40.py.yaml?rev=develop) | サーバーの稼働の状態と停止の進め方 | 更新対象 |
| ドキュメント | [docs/module/MOD-122-43.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-43.py.yaml?rev=develop) | ルールの一覧・検索・書き込みのツール | 更新対象 |
| ドキュメント | [docs/module/MOD-122-44.py.yaml](https://docs.shuhdev.com/rule-inject/docs/module/MOD-122-44.py.yaml?rev=develop) | ツールの応答のモデル | 更新対象 |
| 実装 | [src/rule_inject/server/control.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/control.py) | `track` が POST を全て数え、`_drain_and_stop` が 0 になるまで待つ | 変更対象 |
| 実装 | [src/rule_inject/server/tools.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/tools.py) | `search_rules` は、パスか MCP のツールの呼び出しだけを照合する | 変更対象 |
| 実装 | [src/rule_inject/server/types.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/types.py) | ツールの応答のモデル | 変更対象 |
| 実装 | [src/rule_inject/features/index/check/service.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/check/service.py) | 索引のチェック。`tools` の値がヒットしうるかは確認しない | 変更対象 |
| 実装 | [src/rule_inject/features/index/check/index.schema.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/check/index.schema.yaml) | 索引の JSON Schema | 変更対象 |
| 実装 | [src/rule_inject/features/index/edit/_yaml.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/edit/_yaml.py) | エントリの書き込みの書式 | 変更対象 |
| 実装 | [content/prompts/mcp/rule-inject/tools/search-rules.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/search-rules.yaml) | `search_rules` の description（対象をパスか MCP のツールの呼び出しと記載） | 変更対象 |
| 実装 | [content/prompts/mcp/rule-inject/tools/check-indexes.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/check-indexes.yaml) | `check_indexes` の description（確認する項目を列挙） | 変更対象 |
| 実装 | [tests/integration/server/test_restart_server.py](https://github.com/shuhei1101/rule-inject/blob/develop/tests/integration/server/test_restart_server.py) | 再起動の結合テスト | ケースを追加 |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| 停止の待ちの数え方 | `track` で、`Mcp-Method` ヘッダーが `subscriptions/listen` の POST を数えない。ほかの POST は今までどおり、応答を送信し終えるまで数える | `mcp` 2.2.0 は、ヘッダーと要求本文の `method` が違う要求と、ヘッダーが重複した要求を拒否するため、ヘッダーだけで判別できる（SDK のコードで確認）。検査の対象は、`initialize` のハンドシェイクを使用しないバージョンの要求。従来のバージョンの要求は検査されないが、SDK のクライアントは従来のバージョンで `subscriptions/listen` を送信しない。ヘッダーの無い POST は数える |
| 残ったストリーム | 待ち受けを閉じた後、`GRACEFUL_SHUTDOWN_TIMEOUT`（3 秒）で切る | 値は変えない。2026-12-22 の停止でも、合図の 4 秒後に待ち受けを始めている |
| 上限を過ぎたときのログ | 残った要求のメソッド名と件数を記載する | 数から除外する対象の漏れを、次の発生時に特定するため |
| `search_rules` | `tool_name: Bash` と `arguments.command` を受け、フックと同じ照合（読むパスとコマンド）の結果を返却する | 引数のキーは追加しない |
| `list_rules`・`write_index_entry` | `commands` と `on: [command]` を返却・書き込みする | - |
| 索引のチェック | `mcp__` で始まるツール名にヒットしえない `tools`（`read_by[].tools` を含む）を違反にする。glob は最初のワイルドカードより前、正規表現は `^` に続く固定の文字列で判定し、判定できないパターンは違反にしない | `check_indexes`・`write_index_entry`・`rule-inject-validate-entry` で同じ理由を返却する。手元の全リポジトリの索引に該当するエントリは無い（#262 の受付で確認済み） |
| 稼働中のサーバー | マージの後に、クローンへ develop の commit を取り込み、`systemctl --user restart` で再起動する | 反映作業『MCP サーバーの更新』。稼働中のプロセスは修正前で、`restart_server`・`update_server` は上限の 356 秒まで待つため使用しない |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| 単一ユースケース設計 | `2ea35c0..2dcef2d` | `SC-122-3`・`SC-122-9`・`SC-122-12`・`SC-122-19`・`SC-122-20`・`SC-122-26` |
| 単一ユースケース設計 | `2dcef2d..e2c23a1` | レビューの提案の反映（`SC-122-3`・`SC-122-20`） |
| インターフェース定義設計 | `e2c23a1..d79a7d3` | `IF-122-2`・`IF-122-3`・`IF-122-7`・`IF-122-8`・`IF-122-11`・`NFR-122-1`・`LIB-122-3`・`LIB-122-6` |
| インターフェース定義設計 | `d79a7d3..1460924` | レビューの指摘の修正（`IF-122-3`・`IF-122-7`・`IF-122-8`・`IF-122-11`・`LIB-122-6`） |
| モジュール構成設計 | `1460924..01cff28` | `MOD-122-8`・`MOD-122-10`・`MOD-122-40`・`MOD-122-43`・`MOD-122-44`・`MOD-122-54`、`title` の前置きの除外 |
| モジュール構成設計 | `01cff28..4bc55c3` | レビューの指摘の修正（`MOD-122-8`） |
| モジュール構成設計 | `bab2e9c..9d6dd04` | 実装で追加した関数の記録（`MOD-122-43`） |

## テスト結果

各工程の結果と結合テストの実行範囲は、両方の計画書の変更をまとめて、計画書『プラグイン』の `## テスト結果` に記載した。
