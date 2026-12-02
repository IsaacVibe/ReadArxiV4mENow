# RAVEN — Read ArxiV 4 mE Now

本地运行的 arXiv 天体物理论文阅读助手，支持每日论文筛选、AI 摘要与上下文精读。

## 功能

- 抓取最新 astro-ph 论文，按关键词、作者或领域筛选，多选阅读与比较。
- 生成一句话摘要、今日亮点，进行多轮研究对话；支持 Markdown 和 LaTeX 公式。
- 读取可用的 arXiv / ar5iv 网页原文，无需下载 PDF；原文不可用时明确仅依据摘要。
- 自动保存 AI 摘要、亮点和对话到工作区 JSON，支持导入、导出与恢复。
- 提供筛选／精读布局、可调分栏、浅色／深色主题，以及 80%–200% 整页缩放。

## 安装

需要 Node.js 20.19+（或 22.12+）和 Python 3.9+。

Node.js 可从 [官网](https://nodejs.org/) 安装 LTS 版，自带 npm，无需 Homebrew。卸载 Homebrew 会同时移除由它安装的 Node.js；此时需重新安装。

```bash
git clone https://github.com/IsaacVibe/ReadArxiV4mENow.git
cd ReadArxiV4mENow
npm ci
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp env.example .env
```

在 `.env` 中配置兼容 OpenAI Chat Completions 的模型服务：

```env
VITE_LLM_BASE_URL=http://localhost:11434/v1
VITE_LLM_MODEL=your-model-name
VITE_LLM_API_KEY=
```

将地址和模型名改为实际服务支持的值；服务需允许浏览器跨域请求，本地免密服务可将密钥留空。修改配置后重启网页服务。`.env` 不进入 Git，但密钥会进入浏览器代码，因此仅用于个人本地运行，不要公开含真实密钥的构建产物。

## 使用

在项目目录运行：

```bash
source .venv/bin/activate
python fetch_arxiv_list.py
npm run dev
```

打开终端显示的地址，默认 [http://localhost:5173/](http://localhost:5173/)。未抓取数据时会显示 3 篇公开论文示例。

1. 在左栏搜索、筛选并勾选论文，点击「一句话摘要」或「进入精读」。
2. 点击「今日亮点」生成概览，再由模型结合概览和摘要评选各领域论文。每个领域以约 20% 为目标，不超过 30%，不足 4 篇时不设名额。左栏用莓紫色侧线标记精选论文，点击「精选」可展开查看理由，也可「只看精选」。已有旧概览可点「补选领域精选」，无需重写总结；结果随工作区 JSON 保存。精读区可提问并切换会话。
3. 使用顶栏 `Aa` 调整整页缩放。外观默认跟随系统；macOS 设为「自动」时，网页随系统昼夜切换。顶栏主题按钮依次切换自动、浅色、深色。

每日数据位于 `public/archive/YYYYMM/`，包含 JSON 和 Markdown，`public/latest.json` 指向最新论文。手动启动会按 arXiv 当天公布的条目数与论文 ID 复查。缺少的论文追加在末尾，缺失的原始摘要自动补齐，已有阅读记录保留。

打开 `ArxivExplorer` 时，如果当天的正式目录还没发布，启动器会自动尝试「抢先阅读」，无需手动切换。它从 arXiv 官方 OAI-PMH 接口筛选首次投稿的天文论文，作为当天的候选。旧稿修订、补录元数据不回写历史 JSON 或 Markdown；没有新候选时再查当天官方 RSS。正式名单发布后按 ID 继承笔记和精选，保留抢先版概览及原编号。节假日或延迟公告的论文以正式名单补齐。设置 `RAVEN_EARLY_READING=0` 可关闭抢先阅读。其他抓取方式：

```bash
python fetch_arxiv_list.py --date YYYYMMDD          # 复查仍在 arXiv 周列表中的某一天
python fetch_arxiv.py                              # RSS 抓取
python fetch_arxiv_ids.py 2402.07716 2503.23047      # 指定 arXiv ID
```

默认加载的项目 JSON 会自动写回，一句话摘要、亮点和对话保存在 JSON 中，配套 Markdown 不同步。通过「打开工作区」关联的可写文件也会自动保存；示例数据和「导入 JSON 副本」请使用「导出」。下次打开同一 JSON 即可恢复记录，保存状态见顶栏。

macOS 可运行 `bash start_app.sh` 一键抓取并启动网页。需要工作日本地时间 10:30–13:00 自动抓取时，运行 `bash automation/install.sh`；首次按系统提示授权，时间跟随系统时区。10:30 起每半小时检查一次，13:00 为最后一次；当天数据完整后跳过，超过窗口的休眠补跑也跳过。卸载使用 `bash automation/uninstall.sh`。

启动器会自动寻找系统、nvm、fnm、Volta 或项目 `.runtime/node/bin` 中的 Node.js/npm，也可通过 `RAVEN_NODE_BIN` 指定目录。项目内的运行环境不会提交到 Git；网页启动日志在 `logs/web.log`。若只使用项目内的 Node.js，需要手动运行 npm 命令时，先执行 `source automation/node_runtime.sh && raven_find_node "$PWD"`。
