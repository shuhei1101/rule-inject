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

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/unit/](https://github.com/shuhei1101/rule-inject/tree/develop/tests/unit) | 全実行 | 実行のみ | ✓ | 809 テスト pass（ランナーで実行）<br>`テスト結果/20261222170221_0f47904_単体テスト.log` |

lint の層は、違反が無く終了した（`テスト結果/20261222170221_0f47904_lint.log`）。

### 結合テストの実行範囲

<!-- table: {"kind": "data"} -->

| 変更したファイル | 結果 | 実行する結合テスト | 結合テストが無いエントリーポイント |
| --- | --- | --- | --- |
| `content/prompts/mcp/rule-inject/instructions.yaml` | R7（`tests/integration/server/test_server_start.py` が接続時の instructions を検証する） | `tests/integration/server/test_server_start.py` | - |
| `content/prompts/mcp/rule-inject/tools/write-index-entry.yaml` | R7（`tests/integration/server/test_server_start.py` が起動時の読み込みとツールの一覧を検証する） | `tests/integration/server/test_server_start.py` | - |
| `docs/guide/MCPツール.md` | R7（参照する結合テストが無い） | - | - |
| `docs/guide/索引の書式.md` | R7（参照する結合テストが無い） | - | - |
| `docs/interface/IF-122-2.py.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/interface/IF-122-6.py.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/MCPサーバー.mark.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/README.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/requirements.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/tasks.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/テスト結果/20261222170221_0f47904_lint.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/テスト結果/20261222170221_0f47904_単体テスト.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/テスト結果/20261222170946_0f47904_lint.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/テスト結果/20261222170946_0f47904_結合テスト.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/_common.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/dry-run.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/切り戻し.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/実行.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/疎通確認.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/MCP サーバーの更新/確認.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/反映作業/index.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/281/要件.mark.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/files.yml` | R7（参照する結合テストが無い） | - | - |

<!-- /table -->

### 結合

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/integration/server/test_server_start.py](https://github.com/shuhei1101/rule-inject/blob/develop/tests/integration/server/test_server_start.py) | 全実行 | 実行のみ | ✓ | 6 テスト pass（ランナーで実行）。並列数 1（層に `parallelism` が無いため）<br>`テスト結果/20261222170946_0f47904_結合テスト.log` |

結合テストの工程で再実行した lint の層も、違反が無く終了した（`テスト結果/20261222170946_0f47904_lint.log`）。
