# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [rule-inject の MCP](https://docs.shuhdev.com/rule-inject/docs/mcp-server/MCP-122-1.yaml?rev=develop) | MCP サーバーの構成 | 更新対象。`refs` が文字列のまま残る |
| ドキュメント | [MCPサーバーへの接続時に作業の決まりを受け取る](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-6.yaml?rev=develop)・[書き込みの検査で索引のエントリを検査する](https://docs.shuhdev.com/rule-inject/docs/scenario/SC-122-26.yaml?rev=develop) | 単一ユースケース | `refs` の書式のみ更新 |
| 実装 | [content/prompts/mcp/rule-inject](https://github.com/shuhei1101/rule-inject/tree/develop/content/prompts/mcp/rule-inject) | instructions とツールの description のプロンプトファイル 12 件 | 先頭行のスキーマの URL のみ更新 |

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| `MCP-122-1.yaml` の `refs` | 文字列の 2 要素を、`to`・`type`・`when` の要素に手で書き換える | 変換の対象にならない |
| ツールの設計書とシナリオの `refs` | 変換の後に、参照する場面を記載する | 対象は `requirements.yaml` の `docs` |
| プロンプトファイル | 先頭行のスキーマの URL のタグを `design-schemas/v14.1.0` にする | 本文は変更しない |

## テスト結果

テストと lint の結果・結合テストの実行範囲は、[プラグイン](./プラグイン.mark.md) の `## テスト結果` にまとめて記載する。
