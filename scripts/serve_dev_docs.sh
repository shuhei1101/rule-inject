#!/usr/bin/env bash
# 作業ブランチの project-index.yaml で、project-index と dev-docs を空いているポートで一時的に起動する。
# Usage: scripts/serve_dev_docs.sh {worktree} {project-index のクローン} {dev-docs のクローン} {knowledge のクローン}
set -euo pipefail

if [ "$#" -ne 4 ]; then
  sed -n 's/^# Usage: /Usage: /p' "$0" >&2
  exit 2
fi
worktree=$1 project_index_clone=$2 dev_docs_clone=$3 knowledge_clone=$4

work_dir=$(mktemp -d /tmp/rule-inject-screen.XXXX)
echo "一時のフォルダ: $work_dir"
read -r project_index_port dev_docs_port < <(python3 - <<'PY'
import socket

sockets = [socket.socket() for _ in range(2)]
for item in sockets:
    item.bind(("127.0.0.1", 0))
print(*(item.getsockname()[1] for item in sockets))
PY
)

cat > "$work_dir/project-index.yaml" <<YAML
version: "1"
clone: $project_index_clone
sources:
  - id: rule-inject
    config: [$worktree/project-index.yaml]
    storage: {type: disk}
    scope: {read: ["/**"]}
  - id: knowledge
    config: [$knowledge_clone/project-index.yaml]
    scope: {read: ["/**"]}
YAML
cat > "$work_dir/dev-docs.yaml" <<YAML
version: "2"
clone: $dev_docs_clone
project_index: http://127.0.0.1:$project_index_port
YAML

# プロセスが起動の途中で終わったら、ログを出して止まる
ensure_alive() {
  kill -0 "$(cat "$work_dir/$1.pid")" 2>/dev/null || { cat "$work_dir/$1.log"; exit 1; }
}

PROJECT_INDEX_CONFIG="$work_dir/project-index.yaml" PROJECT_INDEX_PORT=$project_index_port \
  PROJECT_INDEX_STATE_DIR="$work_dir/pi-state" \
  nohup "$project_index_clone/.venv/bin/project-index" serve > "$work_dir/pi.log" 2>&1 &
echo $! > "$work_dir/pi.pid"
until [ "$(curl -s "http://127.0.0.1:$project_index_port/sources" | grep -o '"status":"serving"' | wc -l)" -eq 2 ]; do
  ensure_alive pi
  sleep 2
done

DEV_DOCS_CONFIG="$work_dir/dev-docs.yaml" DEV_DOCS_PORT=$dev_docs_port \
  DEV_DOCS_STATE_DIR="$work_dir/dd-state" KNOWLEDGE_ROOT=$knowledge_clone \
  nohup "$dev_docs_clone/.venv/bin/python" -m dev_docs serve > "$work_dir/dd.log" 2>&1 &
echo $! > "$work_dir/dd.pid"
until grep -q "Uvicorn running" "$work_dir/dd.log"; do
  ensure_alive dd
  sleep 2
done
echo "閲覧 URL: http://127.0.0.1:$dev_docs_port/rule-inject/"
