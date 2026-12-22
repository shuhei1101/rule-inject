# MCP サーバー

## 現状

<!-- table: {"kind": "data"} -->

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [エントリの書き込み](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-2.py.yaml?rev=feat%2Findex%2Fentry-direct-commit) | `write_index_entry` の入出力と制約 | 更新対象。コミットの有無の記載が無い |
| ドキュメント | [エントリの削除](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-1.py.yaml?rev=feat%2Findex%2Fentry-direct-commit) | `delete_index_entry` の入出力と制約 | 更新対象。コミットの有無の記載が無い |
| ドキュメント | [索引のエントリの検査](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-24.py.yaml?rev=feat%2Findex%2Fentry-direct-commit) | `write_docs` の書き込み前に実行する検査のコマンド | 変更しない |
| ドキュメント | [MCP ツールの引数と応答](https://docs.shuhdev.com/rule-inject/docs/guide/MCP%E3%83%84%E3%83%BC%E3%83%AB.md?rev=feat%2Findex%2Fentry-direct-commit) | ツールの公開ドキュメント | 更新対象 |
| ドキュメント | [索引の書式](https://docs.shuhdev.com/rule-inject/docs/guide/%E7%B4%A2%E5%BC%95%E3%81%AE%E6%9B%B8%E5%BC%8F.md?rev=feat%2Findex%2Fentry-direct-commit) | 索引を project-index で配信して検査する方法 | 更新対象。直コミットの記載が無い |
| 実装 | [write-index-entry.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/write-index-entry.yaml) | `write_index_entry` の説明文 | 更新対象 |
| 実装 | [delete-index-entry.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/tools/delete-index-entry.yaml) | `delete_index_entry` の説明文 | 更新対象 |
| 実装 | [edit/service.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/edit/service.py) | エントリの書き込みと削除 | 案 B では変更しない |

<!-- /table -->

## 変更方針

[要件](./要件.mark.md) の推奨の案 B の方針。

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| インターフェース定義 | 『エントリの書き込み』『エントリの削除』の制約に、索引のファイルのみを書き換え、コミットとプッシュをしないことを追加する。直コミットは、索引を配信する配信元で `write_docs`・`delete_docs` の `commit` が受け持つことを補足に記載する | `未確定`（決める工程: インターフェース定義設計）。案と推奨は [要件](./要件.mark.md) |
| ツールの説明文 | 2 つのツールの説明文に、コミットしないことと、`rule_index` の直コミットを許可した配信元では project-index の `write_docs`・`delete_docs` に `commit` を指定できることを追加する | 接続時の instructions は変更しない |
| 公開ドキュメント | 『索引の書式』に直コミットの設定と呼び出し方を、『MCP ツールの引数と応答』にコミットしないことと参照先を記載する | 新規作成は `write_index_entry` で書き込んでから Git でコミットする方法を記載する |
| 既存機能への影響 | 引数・応答・書き込みの処理を変えない | 既存の単体テストと結合テストの合格で確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| インターフェース定義設計 | `b1b890b..468c7f2` | 案 B の内容 |

## テスト結果

### 単体

なし

### 結合

なし
