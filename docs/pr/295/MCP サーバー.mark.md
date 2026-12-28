# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/nonfunctional/NFR-122-1.yaml](https://docs.shuhdev.com/rule-inject/docs/nonfunctional/NFR-122-1.yaml?rev=develop) | 待ちの上限の決定値と根拠 | 更新対象 |
| ドキュメント | [docs/config/CFG-122-1.yaml](https://docs.shuhdev.com/rule-inject/docs/config/CFG-122-1.yaml?rev=develop) | 設定ファイルのキー | 更新対象。タイムアウトのキーは無い |
| ドキュメント | [docs/interface/IF-122-3.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-3.py.yaml?rev=develop) | 再起動の停止の待ち | 更新対象 |
| ドキュメント | [docs/interface/IF-122-11.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-11.py.yaml?rev=develop) | 索引のチェックの問い合わせとファイルを辿る時間 | 更新対象。1 回の呼び出しの上限 212 秒も再算出する |
| ドキュメント | [docs/interface/IF-122-12.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-12.py.yaml?rev=develop) | 設定の再読込の応答 | 更新対象 |
| ドキュメント | [docs/module/](https://github.com/shuhei1101/rule-inject/tree/develop/docs/module) の `MOD-122-37`〜`MOD-122-41`・`MOD-122-34`・設定の読み取りのモジュール | `app.py`・`check_tools.py`・`clone.py`・`control.py`・`dev_docs.py` などの構成 | 更新対象 |
| 実装 | [src/rule_inject/server/](https://github.com/shuhei1101/rule-inject/tree/develop/src/rule_inject/server) | 上限の定数と時間切れのエラー | エラーは上限値を含むが、設定キーを含まない |
| 実装 | [src/rule_inject/shared/_settings_yaml.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/shared/_settings_yaml.py) | 設定ファイルの構文解析 | `global` の値は文字列とリストのみで、入れ子のマップを読み込めない |
| 実装 | [src/rule_inject/shared/settings_keys.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/shared/settings_keys.py) | 許可するキーと既定値 | キーを追加する |
| 実装 | [settings.sample.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/settings.sample.yaml) | 設定ファイルのサンプル | キーを追加する |
| 実装 | [content/prompts/mcp/rule-inject/tools/reload-settings.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/reload-settings.yaml) | `reload_settings` の説明文 | 更新対象。返却する値を列挙している |

<!-- /table -->

project-index への問い合わせは、207 秒の根拠である 2026-10 の実測（p99.9 137.6 秒）より大幅に短縮されている。
2026-12-28 の再測定の結果は次のとおり。

| 配信元 | 回数 | 失敗 | p50 | p99 | p99.9 | 最大 |
| --- | --- | --- | --- | --- | --- | --- |
| `shuhdev-gateway` | 1,000 | 0 | 3.07 秒 | 9.07 秒 | 16.97 秒 | 18.01 秒 |
| `claude-balancer` | 1,000 | 0 | 3.06 秒 | 9.36 秒 | 12.77 秒 | 12.84 秒 |

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| 設定キー | `global.timeouts` のマップに、上限ごとの任意のキーを追加する。値は秒で、1 以上の整数のみを許可する | キーの一覧は `CFG-122-1` に記載した。既定値は `NFR-122-1` が持ち、`CFG-122-1` には記載しない。`_settings_yaml.py` に、`global` の下の 1 段のマップの読み込みを追加する |
| 既定値 | 上書きする値はホームの設定ファイル、既定値はコミットするキーの定義（`settings_keys.py`）に配置する。設定値がある場合は設定値を使用する | 判定フローチャート『設定値の置き場所』の「ホームの設定」と「コミットする既定値」。フックが標準ライブラリのみで読み込むため、既定値は既存のキーと同じ場所に配置する。待ち受けを閉じた後の接続の待ちは起動時、ほかの値はツールの呼び出し時かフックの実行時に読み込む |
| 入れ子の待ち | 外側の設定キーが無い場合は、既定値と、内側の実効値の最大の 1.5 倍を 10 秒単位に切り上げた値の、大きい方にする。外側の指定が内側のどれかを下回る場合は、設定ファイルの誤りにする。`start_server` は、算出した値が許可する上限の 20 秒を超える場合も誤りにする | 内側のみを延長した場合に、外側が先に時間切れになることを防ぐ |
| 時間切れのエラー | 上限値と `global.timeouts` のキー名を含める | `UpdateFailedError`・`tag_check.reason`・再起動の警告ログ・ファイルを辿る時間の案内 |
| 問い合わせの再測定 | 配信元 2 つ（`shuhdev-gateway`・`claude-balancer`）で、`fetch_used_tags` をそれぞれ 1,000 回以上実行する。p99.9 は配信元別に求め、大きい方を採用する | 1 本目は 1 件ずつ、2 本目は 1 本目と並行して、配信元ごとに 500 回ずつ測定する。2 本目に、ほかの問い合わせと重なる条件を含める。測定中の負荷（8 コアで load average 約 28）には、ほかの作業の処理も含まれる |
| 設定の再読込 | 応答に、次のツールの呼び出しかフックの実行から適用されるタイムアウトの実効値（上書きした値・算出した値・既定値）を含める。再起動の後に適用される、待ち受けを閉じた後の接続の待ちは含めない | 待ち受けのポートと同じ扱い。再起動が必要なことは、設定の設計書と手順書に記載する。`reload_settings` の説明文も更新する |

<!-- /table -->

### タイムアウトの一覧

<!-- table: {"kind": "data"} -->

| 箇所 | 待機対象 | 変更前 | 変更後（案） | 導き方・変更しない理由 |
| --- | --- | --- | --- | --- |
| `DEV_DOCS_TIMEOUT` | ネットワークの応答 | 207 秒 | 30 秒 | 実測の最大 18.0 秒に約 1.7 倍の余裕。過ぎてもタグの確認のみを飛ばして続行する |
| `UNMATCHED_SCAN_TIME_LIMIT` | なし（自身の処理の区切り） | 30 秒 | 30 秒 | 待つ相手がいない。上限に達しても失敗せず `next_cursor` で再開する仕様で、値は利用者が承認済み。上書きは可能にする |
| `STOP_DRAIN_TIMEOUT` | 入れ子の待ち | 356 秒 | 60 秒 | 最も長い `check_indexes` 1 回の上限 35 秒に約 1.7 倍の余裕。内側の値を延長した場合は連動する |
| `GRACEFUL_SHUTDOWN_TIMEOUT` | 条件の成立（接続の終了） | 3 秒 | 3 秒 | 変更しない。購読中のクライアントがある場合は、正常な再起動でも上限まで待つため、延長しない |
| `GIT_TIMEOUT`（`git fetch`） | ネットワークの応答 | 49 秒 | 60 秒 | 実測が 3 回のため下限値。公開仕様の値は無い |
| `GIT_TIMEOUT`（そのほかの git） | 条件の成立（コマンドの終了） | 49 秒 | 60 秒 | 下限の 10 秒以上。`git fetch` と同じキーを使用する |
| `UV_SYNC_TIMEOUT` | 長い処理 | 864 秒 | 300 秒 | 最大 86.36 秒に約 3.5 倍の余裕 |
| `MIGRATE_PLAN_TIMEOUT` | 長い処理（CLI） | 57 秒 | 60 秒 | 最大 5.66 秒に約 10 倍の余裕 |
| `DRAIN_POLL_INTERVAL` | なし（確認間隔） | 0.1 秒 | 0.1 秒 | 条件を確認する周期で、タイムアウトではない |

<!-- /table -->

`check_indexes` 1 回の上限は、並行する 2 つの待ちの長い方 30 秒に、実測の余裕 4.071 秒を切り上げた 5 秒を加えた 35 秒になる。

規約の下限値と、内側の上限の合計を適用しない値は、[利用者の回答](https://github.com/shuhei1101/rule-inject/pull/295#discussion_r5070888275)で決定した。

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| 単一ユースケース設計 | `a45e954..f71d708` | `SC-122-2` |
| 単一ユースケース設計 | `f71d708..7b8bebd` | レビューの指摘の修正 |
| データ設計 | `7b8bebd..1a86bfb` | `CFG-122-1` |
| インターフェース定義設計 | `1a86bfb..4f55f63` | `IF-122-3`・`IF-122-4`・`IF-122-6`・`IF-122-11`・`IF-122-12`・`NFR-122-1` |
| インターフェース定義設計 | `4f55f63..ff279f2` | `CFG-122-1`・`IF-122-3`・`IF-122-4`・`IF-122-5`。レビューの指摘の修正 |
| インターフェース定義設計 | `ff279f2..9a63444` | `SC-122-2`・`CFG-122-1`・`IF-122-12`・`NFR-122-1`。タイムアウトの値の再決定 |
| エージェント・MCP サーバー設計 | `9a63444..76f84db` | `MCP-122-1`・`NFR-122-1` |
| モジュール構成設計 | `76f84db..558d7e7` | `MOD-122-34`・`MOD-122-36`〜`MOD-122-41`・`MOD-122-44`・`MOD-122-49`・`MOD-243-1`・`MOD-295-1` |
| モジュール構成設計 | `558d7e7..6018eb3` | `MOD-122-36`・`MOD-122-49`。レビューの指摘の修正 |

## テスト結果

各工程の結果と結合テストの実行範囲は、計画書『[プラグイン](./プラグイン.mark.md)』の `## テスト結果` にまとめて記載する。
