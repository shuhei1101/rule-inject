# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/interface/IF-122-24.py.yaml](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-24.py.yaml?rev=develop) | 索引のエントリの検査 | 更新対象。制約「所要時間」に旧キー名がある |
| ドキュメント | [docs/scenario/SC-122-26.yaml](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-26.yaml?rev=develop) | 書き込みの検査で索引のエントリを検査する | 変更なし。キー名の記載は無い |
| 実装 | [src/rule_inject/features/index/check/cli.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/check/cli.py) | 検査のコマンド | 変更なし。project-index の設定を参照しない |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| 制約「所要時間」 | `script_timeout_sec` を `timeouts.script_sec` に置き換える | 既定値の 30 秒は project-index の現在の設定と一致するため、変更しない |

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| インターフェース定義設計 | `ecb332f..17f8742` | - |

## テスト結果

### 単体

なし（コードを変更しない）

### 結合

なし（インターフェース定義のフローとコードを変更しない）
