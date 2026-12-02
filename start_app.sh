#!/usr/bin/env bash
# =============================================================================
# RAVEN 一键启动脚本（被 ArxivExplorer.app / ArxivExplorer.applescript 调用）
#
# 手动启动复查当天目录；目录无变化且摘要完整时直接复用。
#   1. 等待已在运行的定时抓取（最多 180 秒）；
#   2. 对比远程目录和本地工作区，增量补抓；网络不可用时保留原件；
#   3. 同步 public/latest.json，启动/复用 Vite，打开网页。
#
# 可选环境变量（主要用于调试/测试）：
#   RAVEN_NO_SERVER=1   不启动 Vite
#   RAVEN_NO_OPEN=1     不打开浏览器
#   RAVEN_NODE_BIN     指定包含 node 和 npm 的目录
# =============================================================================

set -u

DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" && pwd )"
cd "$DIR" || exit 1

PY="${RAVEN_PYTHON:-python3}"
if [ -z "${RAVEN_PYTHON:-}" ] && [ -x "$DIR/.venv/bin/python3" ]; then
    PY="$DIR/.venv/bin/python3"
fi
command -v "$PY" >/dev/null 2>&1 || PY="/usr/bin/python3"
source "$DIR/automation/node_runtime.sh"

export TZ="${RAVEN_TZ:-Asia/Shanghai}"
TODAY_YMD="$(date +%Y%m%d)"

# 手动启动始终核对上游目录：哪怕上一次完整，发布方也可能随后补充条目。
# 如果定时抓取正在运行，给它时间完成，再复用同一个带锁的抓取入口。
waited=0
while [ -s .raven_automation.lock/pid ] && kill -0 "$(cat .raven_automation.lock/pid)" 2>/dev/null && [ "$waited" -lt 180 ]; do
    [ "$waited" != 0 ] || echo "⏳ 定时抓取正在进行，等待本轮结束..."
    sleep 5
    waited=$((waited + 5))
done

echo "⏳ 核对 arXiv 今日（${TODAY_YMD}）列表；缺少的论文和摘要会自动补齐。"
if ! RAVEN_MAX_ATTEMPTS=1 RAVEN_RETRY_DELAY_S=0 RAVEN_FETCH_MAX_RETRIES=2 \
    RAVEN_FETCH_TIMEOUT=20 RAVEN_NOTIFY=0 bash automation/run_daily.sh --recheck; then
    echo "⚠️ 本次未能确认抓取完整，将打开已保存的数据；下次启动会再次复查。"
fi

# 同步 public/latest.json，保证前端指向最新文件
if ! "$PY" automation/sync_latest.py; then
    echo "⚠️ 同步 latest.json 失败，继续尝试打开网页。"
fi

# 打印即将打开的数据版本，便于确认用的是 launchd 的结果
"$PY" - <<'PY' || true
import json
try:
    d = json.load(open('public/latest.json', encoding='utf-8'))
    print(f"📄 当前数据: {d.get('latest_file')}")
except Exception:
    print("📄 当前数据: (无 latest.json)")
PY

# 启动/复用 Vite 开发服务器
SERVER_URL="http://localhost:5173"
# 端口监听不代表网页可用（卸载 Node 后旧进程也可能仍在监听）。
server_responds() {
    curl --noproxy '*' -fsS --max-time 2 "$SERVER_URL/" 2>/dev/null | grep -q '/raven-mark.svg' &&
        curl --noproxy '*' -fsS --max-time 2 "$SERVER_URL/@vite/client" >/dev/null 2>&1
}
SERVER_READY=0
if [ "${RAVEN_NO_SERVER:-0}" = "1" ]; then
    echo "（RAVEN_NO_SERVER=1，跳过启动 Vite）"
elif server_responds; then
    echo "✅ 已有 RAVEN 网页服务可用：$SERVER_URL"
    SERVER_READY=1
elif ! raven_find_node "$DIR"; then
    echo "⚠️ 未找到可用的 Node.js/npm（需要 Node.js 20.19+ 或 22.12+）。"
    echo "   若刚卸载 Homebrew，其安装的 Node.js/npm 也可能已被删除。"
    echo "   可从 https://nodejs.org/ 安装 Node.js LTS（自带 npm，无需 Homebrew）。"
    echo "   已安装在其他目录时，请设置 RAVEN_NODE_BIN 为包含 node/npm 的目录。"
elif [ ! -f node_modules/vite/bin/vite.js ]; then
    echo "⚠️ 未找到 node_modules（前端依赖未安装），跳过启动网页。"
    echo "   请在本目录执行：source automation/node_runtime.sh; raven_find_node \"\$PWD\" && npm ci"
elif lsof -i :5173 >/dev/null 2>&1; then
    echo "⚠️ 5173 端口被占用，但 RAVEN 网页未正常响应。请关闭旧服务后重试。"
    echo "   可用 lsof -nP -iTCP:5173 -sTCP:LISTEN 查看占用进程。"
else
    echo "Starting Vite dev server... (Node $(node -v), npm $(npm -v))"
    mkdir -p logs
    nohup npm run dev -- --host localhost --port 5173 --strictPort >logs/web.log 2>&1 < /dev/null &
    SERVER_PID=$!
    for i in $(seq 1 20); do
        sleep 1
        if server_responds; then
            SERVER_READY=1
            break
        fi
        kill -0 "$SERVER_PID" 2>/dev/null || break
    done
    if [ "$SERVER_READY" = "1" ]; then
        echo "Vite dev server is ready on port 5173."
    else
        echo "⚠️ Vite 启动失败，请查看 logs/web.log。"
        echo "   Node: $(node -v 2>/dev/null || echo 未安装) | npm: $(npm -v 2>/dev/null || echo 未安装)"
    fi
fi

# 打开网页
if [ "${RAVEN_NO_OPEN:-0}" = "1" ]; then
    echo "（RAVEN_NO_OPEN=1，跳过打开浏览器）"
elif [ "$SERVER_READY" = "1" ]; then
    echo "Opening arXiv LLM Explorer in your browser..."
    open "$SERVER_URL/"
else
    echo "（网页服务未就绪，跳过打开浏览器；抓取数据不受影响）"
fi

if [ "${RAVEN_NO_SERVER:-0}" != "1" ] && [ "$SERVER_READY" != "1" ]; then
    exit 1
fi
