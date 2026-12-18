#!/bin/bash
set -euo pipefail
umask 077

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

PYTHON="$ROOT/.venv/bin/python"
HOST="127.0.0.1"
PORT="18766"
URL="http://${HOST}:${PORT}/notes/"
STATE_URL="http://${HOST}:${PORT}/notes/state/"

if [ ! -x "$PYTHON" ]; then
  echo "错误: 未找到虚拟环境 $PYTHON，请先按 README.md 安装依赖。"
  exit 1
fi

probe_server() {
  "$PYTHON" - "$STATE_URL" "$HOST" "$PORT" <<'PY'
import json
import socket
import sys
import urllib.error
import urllib.request

state_url, host, port = sys.argv[1], sys.argv[2], int(sys.argv[3])
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
try:
    with opener.open(state_url, timeout=1.0) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        if resp.status == 200 and data.get("ok") is True:
            sys.exit(0)
except urllib.error.HTTPError:
    sys.exit(2)
except Exception:
    pass

sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
sock.settimeout(0.5)
try:
    if sock.connect_ex((host, port)) == 0:
        sys.exit(2)
finally:
    sock.close()
sys.exit(1)
PY
}

status=0
probe_server || status=$?
if [ "$status" -eq 0 ]; then
  echo "发言笔记已在运行，正在打开 $URL"
  open "$URL"
  exit 0
elif [ "$status" -eq 2 ]; then
  echo "错误: ${HOST}:${PORT} 已被其他程序占用，请先关闭占用进程后重试。"
  exit 1
fi

echo "正在启动发言笔记（仅本机 ${HOST}:${PORT}，单进程无自动重载，不主动采集）..."
echo "访问地址: $URL"
echo "按 Ctrl+C 停止服务。"

PARENT_PID=$$
(
  i=0
  while [ "$i" -lt 75 ]; do
    if ! kill -0 "$PARENT_PID" 2>/dev/null; then
      exit 0
    fi
    if probe_server 2>/dev/null; then
      open "$URL"
      exit 0
    fi
    i=$((i + 1))
    sleep 0.2
  done
) &

exec "$PYTHON" "$ROOT/scripts/notes_server.py"
