# Rule Inject

Claude Code がファイルを触る前に、そのファイルに該当する未読ルールのみを案内し、ルールの参照漏れを防ぐプラグイン。

[使い方](./docs/guide/セットアップ.md) ・ [導入](./docs/guide/セットアップ.md#手順) ・ [変更履歴](./docs/guide/変更履歴.md)

```mermaid
flowchart LR
  edit[Claude Code が<br>ファイルを編集する] --> guide[該当する未読ルールの<br>場所を案内し、操作を停止する]
  guide --> read[Claude Code が<br>ルールを参照する]
  read --> retry[同じ操作を再試行すると<br>実行される]
```

## 主な機能

- [未読ルールを案内する](./docs/guide/コアコンセプト-ルールの案内.md): 編集・コマンド・MCP ツールの対象に該当するルールを、参照するまで操作を停止して案内できる
- [ルールを適用する対象を決める](./docs/guide/索引の書式.md): ルールごとに、適用するパス・ツール・コマンドと、操作を停止するかを YAML の索引に記載できる
- [プロジェクトごとに索引を分ける](./docs/guide/設定ファイル.md): 全プロジェクトで使用する索引と、プロジェクトのみで使用する索引を組み合わせられる
- [索引を確認・編集する](./docs/guide/MCPツール.md): 有効なルールの検索と、索引のチェック・編集を Claude Code から実行できる

## 仕組み

```mermaid
flowchart LR
  user([利用者])

  subgraph pc[利用者の端末]
    cc[Claude Code]
    hook[rule-inject のフック]
    server[rule-inject の MCP サーバー]
    index[(ルールの索引とルール)]
    record[(既読の記録)]
  end

  user -->|ルールと索引を記載する| index
  cc -->|操作の前後に呼び出す| hook
  hook -->|該当するルールを検索する| index
  hook -->|参照したルールを記録する| record
  cc -->|索引の確認・編集を依頼する| server
  server --> index
  server --> record
```

MCP サーバーが停止していても、フックの案内は動作します。

## 導入

Claude Code で実行してください。

```text
/plugin marketplace add shuhei1101/rule-inject
/plugin install rule-inject@rule-inject
/rule-inject:global-setup
```

前提条件と、ルールの索引を記載する手順は [セットアップ](./docs/guide/セットアップ.md) を参照してください。

## ドキュメント

| タブ | 内容 |
| --- | --- |
| [使い方](./docs/guide/セットアップ.md) | 導入の手順と、案内の仕組み |
| [設計書](./docs/architecture/ARCH-122-1.yaml) | アーキテクチャ図・シナリオ・インターフェース定義などの設計書 |
| [規約](./rules.yaml) | このリポジトリで適用するルールの索引 |
| [リファレンス](./docs/guide/設定ファイル.md) | 設定ファイル・環境変数・索引の書式・MCP ツール |

公開サイト: https://shuhei1101.github.io/rule-inject/
