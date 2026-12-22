# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [エントリの書き込み](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-2.py.yaml?rev=develop) | `write_index_entry` の入出力と制約 | 更新対象。制約「コミット」 |
| ドキュメント | [サーバーの起動](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-6.py.yaml?rev=develop) | 接続時の instructions に記載する内容の制約 | 更新対象。制約「instructions」 |
| ドキュメント | [エントリの削除](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-1.py.yaml?rev=develop) | `delete_index_entry` の入出力と制約 | 変更しない。直コミットの記載は削除のみを扱う |
| ドキュメント | [索引のエントリの検査](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-24.py.yaml?rev=develop) | `write_docs` の書き込み前に実行する検査のコマンド | 変更しない |
| ドキュメント | [索引の書式](https://docs.shuhdev.com/rule-inject/docs/guide/%E7%B4%A2%E5%BC%95%E3%81%AE%E6%9B%B8%E5%BC%8F.md?rev=develop) | エントリを直コミットする設定と方法 | 更新対象 |
| ドキュメント | [MCP ツールの引数と応答](https://docs.shuhdev.com/rule-inject/docs/guide/MCP%E3%83%84%E3%83%BC%E3%83%AB.md?rev=develop) | ツールの公開ドキュメント | 更新対象。`write_index_entry` の説明 |
| 実装 | [write-index-entry.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/write-index-entry.yaml) | `write_index_entry` の説明文 | 更新対象 |
| 実装 | [instructions.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/instructions.yaml) | 接続時の instructions | 更新対象 |

<!-- /table -->

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| インターフェース定義 | 『エントリの書き込み』の制約「コミット」の補足で、直コミットの対象を新規作成と書き換えにし、新規作成を `write_docs` で実行できない旨の文を削除する。『サーバーの起動』の制約「instructions」で、直コミットの対象を新規作成・書き換え・削除にする | - |
| ツールの説明文 | `write_index_entry` の説明文で、直コミットの対象を新規作成と書き換えにし、新規作成を Git でコミットする旨の文を削除する | - |
| 接続時の instructions | 直コミットの対象を新規作成・書き換え・削除にする | 4,096 字以内を保つ |
| 『索引の書式』 | 操作ごとの表の新規作成を、`write_docs` の `create` に `commit` を指定する方法にする。`kind` と `new_path`（索引のパス）を指定して `id` を省くこと、エントリが索引の末尾に追加されること、呼び出しの例を記載する | project-index の v0.2.0 以前のタグでは `create` が断られることも記載する |
| 『MCP ツールの引数と応答』 | `write_index_entry` の参照先の文を、新規作成と書き換えの直コミットの案内にする | - |
| 既存機能への影響 | 引数・応答・書き込みの処理を変えない | 既存の単体テストと結合テストの合格で確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| インターフェース定義設計 | `8f2738e..c049d19` | - |
| ドキュメント修正 | `c049d19..9afc1f2` | MCPツール・索引の書式 |

## テスト結果

### 単体

未実行

### 結合テストの実行範囲

未判定

### 結合

未実行
