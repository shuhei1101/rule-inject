# MCP サーバー

## 現状

| 分類 | ページ / ファイル | 概要 | 補足 |
| --- | --- | --- | --- |
| ドキュメント | [docs/mcp-server/MCP-122-1.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/docs/mcp-server/MCP-122-1.yaml) | MCP サーバーの設計書 | 長文の修正が必要 |
| ドキュメント | [docs/module/MOD-122-53.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/docs/module/MOD-122-53.yaml) | サーバーの全体構成 | 更新対象 |
| 実装 | [content/prompts/mcp/rule-inject](https://github.com/shuhei1101/rule-inject/tree/develop/content/prompts/mcp/rule-inject) | instructions とツールの説明文 12 件 | スキーマの URL を更新 |
| 実装 | [src/rule_inject/features/index/check/index.schema.yaml](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/features/index/check/index.schema.yaml) | 索引のスキーマ | 案 A の対象 |
| 実装 | [src/rule_inject/server/tools.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/tools.py)・[src/rule_inject/server/types.py](https://github.com/shuhei1101/rule-inject/blob/develop/src/rule_inject/server/types.py) | ルールの一覧・検索・エントリの編集のツールと応答の型 | 案 A の対象 |

## 変更方針

設計書のスキーマの移行は、[プラグイン](./プラグイン.mark.md) の計画書の方針に従う。

| 対象 | 方針 | 補足 |
| --- | --- | --- |
| 索引のチェック | 追加するキーの書式を検査する | - |
| 索引のチェックでの除外したエントリの扱い | `paths` のヒットの確認のみ対象から除外し、ルールの場所の実在・変数参照・正規表現・タグのパターンは確認する | 場所とタグの誤りは、プロジェクトによらず修正が必要なため |
| エントリの書き込み・一覧 | 追加するキーを書き込み、一覧で返却する。指定したプロジェクトを除外するエントリは、有効なエントリと分けて返却する | 有効なエントリに含めると、案内されない理由を一覧で確認できないため |
| ルールの検索 | 追加するキーの条件を、ルール案内と同じ結果で判定する | - |
| ツールの説明文 | ルールの一覧の説明文に、除外するエントリを追加する | エントリの編集・検索・チェックの説明文は、キーを列挙していないため変更しない |

## テスト結果

[プラグイン](./プラグイン.mark.md) の計画書にまとめて記載する。
