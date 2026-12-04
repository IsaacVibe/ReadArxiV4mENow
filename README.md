# RAVEN — Read ArxiV 4 mE Now

RAVEN 是为天体物理研究者做的本地 arXiv 阅读台。早上先看 `astro-ph` 哪些新稿值得读，再把感兴趣的几篇放进同一个研究对话。论文、摘要和笔记留在同一份工作区里，第二天重新打开，还能从上次读到的地方继续。

[每日工作流](#每日工作流) · [快速上手](#快速上手) · [抓取与保存](#抓取与保存)

![浅色筛选界面：左侧按子领域浏览论文，并展开高能天体精选的入选理由；右侧是今日研究概览。](docs/images/screening-light.png)

*浅色 · 筛选。左栏莓紫色侧线表示领域精选，绿色勾选框表示已加入精读。图中取 2026 年 4 月 28 日的 9 篇公开论文演示；两张截图里的中文概览、推荐理由和问答均为据公开摘要编写的示例。*

## 每日工作流

1. **看今天有什么。** 打开「今日亮点」，先读基于摘要生成的概览。按子领域筛选，或搜索标题、作者、摘要和 arXiv ID。「只看精选」可缩短列表；点开「精选」可看推荐理由。每个领域以约 20% 为目标，上限 30%；不足 4 篇不设名额，也可以少选或不选。
2. **从略读转入精读。** 勾选一篇或多篇，可先生成「一句话摘要」。点「进入精读」查看所选论文，再点「精读已选」或直接提问。多选适合问具体的比较问题，例如“两篇论文对吸积率的假设有什么不同？”
3. **核对回答，再留下笔记。** 精读优先取 arXiv 或 ar5iv 的网页正文，不下载 PDF。展开回答下的「本次回答的资料依据」，可以逐篇看到用的是网页正文、原文节选还是仅有摘要。对话保留论文编号，可以切回旧会话继续追问。

![深色精读界面：围绕灯塔脉冲星细丝的偏振观测提问，回答中渲染了数学符号，并展开资料依据，标明本例仅据摘要。](docs/images/reading-dark.png)

*深色 · 精读。这个例子只有摘要，因此回答下方显示「0/1 篇取得网页正文」。顶栏可切换主题或跟随系统；`Aa` 可将整页缩放至 80%–200%，两栏宽度可拖动调整。*

## 快速上手

**先试界面只需 Node.js**（20.x 至少 20.19，22.x 至少 22.12，或更高的主版本）。安装包自带 npm。克隆后执行：

```bash
git clone https://github.com/IsaacVibe/ReadArxiV4mENow.git
cd ReadArxiV4mENow
npm ci
npm run dev
```

只试示例可跳过存档设置。首次使用真实论文时，先运行 `python3 configure_archive.py` 选择存档目录，再启动（或重启）服务。打开终端显示的本地地址（默认 `http://localhost:5173`）。新克隆会加载 **3 篇公开示例论文**，搜索、筛选和查看摘要都不需要模型密钥。`npm run dev` 只开网页，不会顺带抓取当天论文。

**要抓取每日论文**，另需 Python 3.9+。在项目目录执行一次：

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

首次在终端运行 `bash start_app.sh` 会询问存档目录（默认 `~/RAVEN Papers`）。打开应用只读取归档；显式运行 `bash start_app.sh --fetch` 才会抓取并打开网页。可随时用 `python3 configure_archive.py` 重新选择目录。喜欢双击启动的，可在项目目录执行一次 `osacompile -o ArxivExplorer.app ArxivExplorer.applescript`，并将生成的 App 留在该目录。也可以在已激活的 Python 环境中运行 `python fetch_arxiv_list.py` 抓取最近一期正式目录，再用 `npm run dev` 打开网页。

**要使用 AI 摘要、精选和对话**，在项目根目录新建 `.env`（也可从 `env.example` 复制），填写兼容 OpenAI Chat Completions 的服务。例如，使用本机 Ollama 时：

```dotenv
VITE_LLM_BASE_URL=http://localhost:11434/v1
VITE_LLM_MODEL=your-local-model
VITE_LLM_API_KEY=
```

模型名换成服务中实际可用的名称；免密服务可留空 Key。服务需允许浏览器跨域请求（CORS）。修改 `.env` 后重启网页服务。

> 工作区保存在本机，但使用云端模型时，提问及所需的论文内容会发往所配置的服务。`VITE_` 密钥对浏览器可见；不要公开分享带真实密钥的构建产物或网页服务。

## 抓取与保存

<details>
<summary><strong>正式目录还没发布：「抢先阅读」怎么工作？</strong></summary>

手动运行 `bash start_app.sh --fetch` 和定时抓取都只收录 `astro-ph` 当日页 **New submissions** 分组的新稿，不收交叉投稿或修订。目录尚未就绪时，默认通过官方 OAI-PMH 接口寻找主分类为天文、只有 v1 且首次投稿落在本轮时段的候选；找到候选后，左栏标题变为「抢先阅读」。没有新候选时再查当天官方 RSS。如果仍无当天数据，网页可继续打开已有的最近一期。

下次手动抓取会重新核对正式名单，补齐缺失论文和摘要。正式收录的论文按 arXiv ID 继承一句话摘要和精选；未收录的候选不留在正式论文列表中。已有的抢先版概览连同原编号保留，避免旧引用错指论文。OAI 中旧稿的修订不会触发回写历史归档。要单次关闭抢先阅读，可运行 `RAVEN_EARLY_READING=0 bash start_app.sh --fetch`。

</details>

<details>
<summary><strong>macOS 工作日定时抓取，以及手动补抓</strong></summary>

仅在承担定时抓取的设备运行 `bash automation/install.sh` 并按系统提示授权。工作日按本地时间 **09:30–15:00 每 15 分钟**核对主站新稿 ID；日期及名单不变且本地数据完整时不下载单篇摘要、不重写归档。原有 8 个时点保留抢先阅读与午报重试，其余时点不查 OAI/RSS。需要停用时运行 `bash automation/uninstall.sh`。

在已激活的 Python 环境中，也可以手动指定来源：

```bash
python fetch_arxiv_list.py --date YYYYMMDD       # 核对该日新稿；过期日期须已有经 New submissions 确认的名单
python fetch_arxiv.py                            # 抓取官方 RSS
python fetch_arxiv_ids.py 2402.07716 2503.23047   # 按 ID 生成单独的论文 JSON
```

遇到 `CERTIFICATE_VERIFY_FAILED` 时，多次重试同一连接通常无效。在手动抓取所用的 Python 环境中运行 `python3 -m pip install -r requirements.txt`。macOS 的 Python 3.10+ 安装依赖后使用系统证书验证；若单位要求专用 CA，可用 `--ca-bundle` 指向 IT 提供的 PEM 文件，无需关闭验证。

如果启动器找不到 npm，可用 `RAVEN_NODE_BIN` 指定包含 `node` 和 `npm` 的目录。网页启动日志在 `logs/web.log`。

</details>

<details>
<summary><strong>哪些内容会自动保存？</strong></summary>

选定存档目录后，每日归档位于其中的 `YYYYMM/`；网页直接发现最新一期，不复制到项目。未配置的旧安装仍可读取旧的 `public/archive`。JSON 保存论文和阅读记录，配套 Markdown 是论文清单，不随 AI 对话更新。

| 当前打开的数据 | 怎样保留改动 |
| --- | --- |
| 默认加载的可写项目归档、通过「打开工作区」关联的可写 JSON | 一句话摘要、今日亮点、领域精选和对话自动写回。下次打开同一 JSON 即可恢复。 |
| 内置示例、「导入 JSON 副本」，或浏览器未取得写入权限 | 点击顶栏「导出」保存副本。 |

顶栏会显示「自动保存」「已保存」或「请导出保存」。旧归档如果已有概览但没有精选，可在「今日亮点」里点「补选领域精选」，无需重新生成概览。

</details>

已安装的项目可运行 `python3 configure_archive.py --migrate "/绝对路径/存档目录"`。迁移校验原文件，已有不同内容的同名文件放在对应目录的 `imports/`，不覆盖。每台设备独立配置自己的路径；云盘是可选的普通文件夹，不需要机器人或云服务账号才能使用。本机路径、密钥与文章不会提交。选择目录后请重启网页服务。

同一天的论文和精读记录仍在同一份 JSON。可见的并发修改按论文链接保留一句话总结；同一项有冲突时提示导出再重开。云盘异步同步不等于分布式锁，离线时不要在两端同时编辑同一天的工作区。

## 研究午报

工作日 12:00 这轮抓取结束后，后台使用 `.env` 中的 `VITE_LLM_BASE_URL`、`VITE_LLM_MODEL` 和 `VITE_LLM_API_KEY`，无需打开网页。只向模型发送论文标题、分类、arXiv ID 和公开摘要，不读取私人笔记或对话。上午已抓齐也会生成。可在 `.env` 设 `RAVEN_REPORT_ENABLED=0` 关闭自动生成。

存档内 `YYYYMM/reports/YYYY-MM-DD/noon.md` 是不可覆盖的午间快照：先列 FRB / 脉冲星直接射电观测，再列 FRB 应用与脉冲星多波段，最后最多一篇跨领域实测精选。仅有抢先数据时标明待核对；无当日数据时写明未取得数据，不调用模型。机器中午休眠时，以中午后首次实际运行的数据为准。正式名单有变化时另写 `reviewed.md`，复用未变论文的分类，重新选择全日精选。模型失败不发布半篇报告，之后的运行可从已完成批次继续。手动生成或重试当天报告：`python3 research_report.py`（中午前手动执行也会固定当日快照）。

原有 `reports/YYYY-MM-DD` 在生成机器上作为目录链接保留，兼容既有本地工具；可用 `RAVEN_REPORT_DIR` 自定义输出目录。RAVEN 不负责消息投递。
