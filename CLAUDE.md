# Rule Inject

Claude Code がファイルを触る前に、そのファイルに該当するルールをコンテキストへ案内するプラグイン。

## ドキュメント

実体は [docs/](./docs/) にある。
使い方の手順書は [guide](./docs/guide/) の機能ごとのフォルダ、設定と索引のキーは [設定の設計書](./docs/config/CFG-122-1.yaml) にある。

着手前に索引を検索して読む。

```bash
PROJECT_ROOT="$PWD" PYTHONPATH="$AI_MONITOR_HOME/src" python3 -m ai_monitor.inject.build_docs_index
```
