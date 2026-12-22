# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [rule-inject の MCP](https://docs.shuhdev.com/rule-inject/docs/mcp-server/MCP-122-1.yaml?rev=develop) | 接続の仕方と提供するツールの一覧 | リファレンスの表示先にする |
| ドキュメント | [MCPツール](https://docs.shuhdev.com/rule-inject/docs/guide/MCP%E3%83%84%E3%83%BC%E3%83%AB.md?rev=develop) | 11 個のツールの引数と応答を手で記載したページ | 設計書へ移して削除する |
| ドキュメント | [docs/interface/](https://github.com/shuhei1101/rule-inject/tree/develop/docs/interface) の `IF-122-1`〜`IF-122-5`・`IF-122-7`〜`IF-122-12` | ツールごとのインターフェース定義 | 移動先。リファレンスの表示先にする |

<!-- /table -->

## 変更方針

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| ツールの引数と応答 | `MCPツール.md` のツールごとの記述をインターフェース定義と照合し、欠けている記述のみを移す | ツールの入出力は変えない |
| 全てのツールに共通する記述 | `project_dir`・`format`・`session_env`・エラーになる条件・確認を省く動作のうち、欠けている記述を `MCP-122-1` へ移す | - |
| リファレンスのタブ | `MCP-122-1` を先頭に、ツールのインターフェース定義を「設計書」タブと同じ順で並べる | ページ名は設計書のタイトルのままにする |

## テスト結果

なし。MCP サーバーのコードを変更しない。
