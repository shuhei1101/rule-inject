# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| 実装 | [admin_tools.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/admin_tools.py) | サーバーの管理のツール。設定ファイルの場所を `_read_config_path` で求める | コメントの追加 |
| 実装 | [tools.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/tools.py) | `configured_config_path` は、`RULE_INJECT_CONFIG` が無い場合に `None` を返却する | 変更なし |
| ドキュメント | [サーバーの再起動](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-3.py.yaml?rev=develop) | 停止の待ちと待ち受けの閉じ方 | 変更なし。MOD-122-53 の「停止の 2 工程」と同じ内容を持つ |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| `_read_config_path` | `tools.configured_config_path` を使用しない理由（既定のパスのファイルを読み込んだ場合も `None` を返却するため）をコメントに記載する | 動作は変更しない |

`notes` の移動先の一覧は、[プラグイン](./プラグイン.mark.md)の計画書に記載する。

## テスト結果

単体テスト・lint の結果と結合テストの実行範囲は、[プラグイン](./プラグイン.mark.md)の計画書にまとめて記載する。
