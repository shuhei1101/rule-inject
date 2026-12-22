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
| 実装 | [edit/service.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/edit/service.py) | エントリの書き込みと削除 | 変更しない |
| ドキュメント | [サーバーの起動](https://docs.shuhdev.com/rule-inject/docs/interface/IF-122-6.py.yaml?rev=feat%2Findex%2Fentry-direct-commit) | 接続時の instructions に記載する内容の制約 | 更新対象 |
| 実装 | [instructions.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/content/prompts/mcp/rule-inject/instructions.yaml) | 接続時の instructions | 更新対象。索引の編集手段を 2 つのツールに限定している |

<!-- /table -->

## 変更方針

<!-- table: {"kind": "data"} -->

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| インターフェース定義 | 『エントリの書き込み』『エントリの削除』の制約に、索引のファイルのみを書き換え、コミットとプッシュをしないことを追加する。エントリの書き換えと削除の直コミットは `write_docs`・`delete_docs` の `commit` が受け持つことと、必要な設定を補足に記載する | 必要な設定は [要件](./要件.mark.md) |
| ツールの説明文 | 2 つのツールの説明文に、コミットしないことと、エントリの書き換え・削除を直コミットする場合は project-index の `write_docs`・`delete_docs` に `commit` を指定できることを追加する | 新規作成の直コミットは案内しない |
| 接続時の instructions | 索引の編集手段の文に、エントリの書き換え・削除を直コミットする場合は `write_docs`・`delete_docs` を使用できることを追加し、『サーバーの起動』の制約も合わせる | 4,096 字以内を保つ |
| 公開ドキュメント | 『索引の書式』に直コミットの設定（端末の設定とワークツリーを含む）と呼び出し方を、『MCP ツールの引数と応答』にコミットしないことと参照先を記載する | 新規作成は `write_index_entry` で書き込んでから Git でコミットする方法を記載する |
| 既存機能への影響 | 引数・応答・書き込みの処理を変えない | 既存の単体テストと結合テストの合格で確認する |

<!-- /table -->

## 設計書の確定コミット

| 工程 | 範囲 | 補足 |
| --- | --- | --- |
| インターフェース定義設計 | `b1b890b..468c7f2` | - |
| インターフェース定義設計 | `468c7f2..798f275` | レビューの指摘の修正。サーバーの起動の制約も変更した |
| ドキュメント修正 | `798f275..c563927` | MCPツール・索引の書式 |
| ドキュメント修正 | `c563927..14ceb37` | レビューの提案の反映。実装と同じ commit に含めた |

## テスト結果

### 単体

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/unit/](https://github.com/shuhei1101/rule-inject/tree/develop/tests/unit) | 全実行 | 実行のみ | ✓ | 716 テスト pass<br>`テスト結果/20261222142029_14ceb37_単体テスト.log` |

lint の層は、新規の違反が無く終了した（`テスト結果/20261222142029_14ceb37_lint.log`）。

### 結合テストの実行範囲

<!-- table: {"kind": "data"} -->

| 変更したファイル | 結果 | 実行する結合テスト | 結合テストが無いエントリーポイント |
| --- | --- | --- | --- |
| `content/prompts/mcp/rule-inject/instructions.yaml` | R7（`tests/integration/server/test_server_start.py` が接続時の instructions を検証する） | `tests/integration/server/test_server_start.py` | - |
| `content/prompts/mcp/rule-inject/tools/delete-index-entry.yaml` | R7（`tests/integration/server/test_server_start.py` が起動時の読み込みとツールの一覧を検証する） | `tests/integration/server/test_server_start.py` | - |
| `content/prompts/mcp/rule-inject/tools/write-index-entry.yaml` | R7（`tests/integration/server/test_server_start.py` が起動時の読み込みとツールの一覧を検証する） | `tests/integration/server/test_server_start.py` | - |
| `docs/guide/MCPツール.md` | R7（参照する結合テストが無い） | - | - |
| `docs/guide/files.yml` | R7（参照する結合テストが無い） | - | - |
| `docs/guide/索引の書式.md` | R7（参照する結合テストが無い） | - | - |
| `docs/interface/IF-122-1.py.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/interface/IF-122-2.py.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/interface/IF-122-6.py.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/MCPサーバー.mark.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/README.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/requirements.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/tasks.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/テスト結果/20261222142029_14ceb37_lint.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/テスト結果/20261222142029_14ceb37_単体テスト.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/テスト結果/20261222142503_14ceb37_lint.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/テスト結果/20261222142503_14ceb37_結合テスト.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/_common.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/dry-run.log` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/切り戻し.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/実行.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/疎通確認.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/MCP サーバーの更新/確認.py` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/反映作業/index.yaml` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/274/要件.mark.md` | R7（参照する結合テストが無い） | - | - |
| `docs/pr/files.yml` | R7（参照する結合テストが無い） | - | - |

<!-- /table -->

### 結合

| ファイル | メソッド | 変更種別 | 結果 | 補足 |
| --- | --- | --- | --- | --- |
| [tests/integration/server/test_server_start.py](https://github.com/shuhei1101/rule-inject/blob/develop/tests/integration/server/test_server_start.py) | 全実行 | 実行のみ | ✓ | 6 テスト pass。並列数 1（層に `parallelism` が無いため）<br>`テスト結果/20261222142503_14ceb37_結合テスト.log` |

結合テストの工程で再実行した lint の層も、新規の違反が無く終了した（`テスト結果/20261222142503_14ceb37_lint.log`）。
