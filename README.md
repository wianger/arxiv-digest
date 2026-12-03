# arXiv digest

> 每天从 arXiv 抓取你关心的研究方向，**摘要初筛 + arXiv HTML 全文深读**，每篇入选论文都给出详细介绍，再附一条该领域「不得不读」的经典资源，推送到 Telegram 和邮箱。

[![CI](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml)
[![Daily digest](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#contributing)

<table>
<tr>
<td align="center" valign="top"><img src="docs/preview-email-mobile.png" width="300" alt="手机端邮件"><br><sub><b>手机端</b>（390px 渲染）</sub></td>
<td align="center" valign="top"><img src="docs/preview-email.png" width="470" alt="桌面端邮件"><br><sub><b>桌面端</b>（600px 卡片）</sub></td>
</tr>
</table>

## 为什么做这个

arXiv 每天在 `cs.AI` / `cs.OS` / `cs.PL` 这些分类里有几百篇新论文，摘要里全是 "we propose a novel framework"。
通用订阅服务没法按**你的研究品味**筛选，最后要么被淹没，要么漏掉真正相关的工作。

`arXiv digest` 的目标：**每天只读 2~5 篇真正值得读的论文，每篇都有读完正文才写得出的介绍**，剩下的交给规则和 LLM 过滤。
它面向 AI 系统 / AI infra 方向的研究者与工程师，默认覆盖**整个 AI Infra**：LLM 推理/服务系统、分布式训练、
编译器与 kernel、GPU/加速器、agent 运行时/沙箱、存储与网络。
另外默认开启**「AI 前沿」独立板块**：通用 AI 研究（LLM/agent/推理、ML 方法与模型、多模态、RL、评估）与 AI Infra
**分开评分、分开阈值、分开名额**，同一天两份推荐互不挤占。

## 特性

| | |
|---|---|
| 🎯 **主题驱动抓取** | arXiv API 布尔检索 + **RSS 回退**（API 被限流时自动切），跨天自动去重 |
| 🧠 **AI / AI Infra 双板块** | 通用 AI（模型/agent/推理/评估）与 AI Infra 独立评分、独立阈值、独立名额；日报/邮件/TG 分板块呈现 |
| 🧪 **两阶段打分** | ①摘要批量初筛 → ②摘要分前 N 篇抓 **arXiv HTML 全文**深读再评分，专治标题党 |
| 📚 **会议新论文** | 从 OSDI / NSDI / FAST / ATC（USENIX）、MLSys、NeurIPS、ICML（PMLR）的官方论文集补上**不在 arXiv 上**的已录用论文，同样读完 PDF 全文再打分，日报单独一节 |
| 📖 **每篇都详细介绍** | 入选论文统一给出：详细摘要 / 机制要点 / 实验数据 / 局限 / 标签 / 链接 |
| 🎓 **领域必读每日必达** | 每天必发 1 条经典论文、博客、工具或新闻源（即使 0 篇达标、甚至当天没有新论文也照常推送） |
| 🔁 **读完反馈闭环** | 在 TG 里对某篇回复 `+`/`-`/👍/👎 → 记录反馈，实时参与打分并更新兴趣画像 |
| 🚫 **绝不重复推送** | `state/pushed.json` 记录推送历史，30 天内同一篇论文（即使 `--force` 重跑）也不会再推 |
| ✉️ **邮件内反馈** | 邮件卡片带「👍 值得读 / 👎 不相关」按钮，点击生成 GitHub Issue，收集器自动记录并关闭 |
| ⚖️ **主题权重学习** | 按 topic / tag 的点赞率做可解释的分数微调（±0.3~0.5），减少对提示词调参的依赖 |
| 📈 **多源信号** | 会议接收（comment 字段，按 accepted/appear + 会议名/年份的上下文匹配，避免误判；ATC 2026 起识别为 ACM SIGOPS ATC）+ Semantic Scholar 引用数，作为小幅加分，并在卡片显示 🎓 发表信息 |
| 🖼️ **论文自动配图** | 从 arXiv HTML 的 figure 里挑「架构/概览图」（caption 关键词 + 真实尺寸过滤），CID 内嵌进邮件 |
| 🛡️ **LLM 重试 + 降级** | 单次调用失败自动重试（可配退避）；某批打分失败降级关键词兜底，不让整天任务挂掉 |
| 🔔 **推送失败可见** | 所有渠道失败时发 TG 告警并以非 0 退出；状态仍会提交（persist 用 `always()`） |
| 🗜️ **配图压缩** | Pillow 缩到 1100px / JPEG 82：实测 1.3MB 架构图 → ~107KB，邮件更轻 |
| 🗓️ **周日周报** | 每周日 10:00 汇总最近 7 天入选 / 反馈 / 必读，含**本周最值得读、阈值变化、反馈分布、关键词建议**（邮件同样是移动端响应式） |
| 🛟 **失败自动补跑 + 告警** | 当天还没成功运行时，13:30 的 `retry.yml` 再补跑一次；任何工作流失败（异常、超时、push 失败）都会发 TG 告警 |
| ♾️ **阈值制选片** | 达到分数线全部保留（不设数量上限）；没有达标论文时，推当天最高分的 1 篇并注明原因 |
| 📬 **双通道推送** | Telegram 分条卡片（可展开详情、带图卡片）+ 邮件 HTML 卡片归档（**移动端响应式**：单列、大字号、整行按钮） |
| 🕗 **零服务器** | GitHub Actions 定时跑（北京时间 08:30 / 10:30 / 12:30 三个时间点兜底），成本 ≈ 0（LLM 约 ¥0.2/天） |
| 🔧 **完全可调** | `interests.md` 兴趣画像、`config.toml` 主题/分数线、`must_read.toml` 必读清单 |

## 工作方式

```
               ┌────────────────────┐      ┌─────────────────────┐
  config.toml  │ ① 抓取             │      │ ② 去重 + 热度信号    │
  topics/关键词 │ arXiv API          │ ───→ │ seen.json / HF 赞数 │
               │ 分类 ∧ 关键词 ∧ 时间窗│      └──────────┬──────────┘
               └────────────────────┘                 │ 候选池（30~80 篇）
                                         ┌────────────▼────────────┐
                                         │ ③ 摘要初筛（LLM 批量打分）│  interests.md
                                         │ 4 维：机制/契合/可信/新意 │
                                         └────────────┬────────────┘
                                         ┌────────────▼────────────┐
                                         │ ④ 全文深读（前 N 篇）     │  arXiv HTML
                                         │ 抓 HTML → 节选 → 二次打分 │  缺失时 PDF 回退
                                         │ 生成：详细介绍/要点/数据/局限│
                                         └────────────┬────────────┘
                                         ┌────────────▼────────────┐
                                         │ ⑤ 阈值制选片 + 渲染       │  must_read.toml
                                         │ TG 分条详细 / 邮件卡片     │  每日轮播 1 条
                                         └─────────────────────────┘
```

**为什么用 arXiv HTML 而不是 PDF 解析？**
arXiv 从 2023 年起为绝大多数论文生成官方 HTML（LaTeXML），保留章节结构、表格和公式的 LaTeX 源码。
直接抓 `arxiv.org/html/<id>` 比 PDF → Markdown（marker / markitdown / MinerU）快一个数量级、零依赖、无需 GPU 模型，
而且没有扫描件/双栏排版问题。官方 HTML 缺失的论文先试 **ar5iv**（arXiv Labs 的 HTML 转换，新旧论文都常有），
再用 **pypdf 抽取 PDF 文本**回退；都取不到的论文当天不入选（**必须读完全文才能评分入选**），也不会被标记已读，
下次运行自动重试深读。每篇失败的具体原因（如「arXiv HTML：HTTP 404；PDF：未安装 pypdf」）会写进日志，
周报自检汇总全文来源和失败次数。

精读结果按「提示词 + 模型 + 思考模式 + 节选长度 + 论文版本」缓存在 `state/deep_cache.json`（默认保留 14 天），
推送失败后补跑、`--force` 重跑时不重复调用模型。每次运行结束会打印分阶段耗时（`[耗时]` 一行），周报里有汇总。

### 会议新论文

不少系统方向的好论文只发在会议论文集里，不挂 arXiv。`[venues]` 打开后，每天跑完 arXiv 流程再处理会议论文：

1. 各会议的官方论文页每 7 天重抓一次（USENIX technical-sessions 页、proceedings.mlsys.org、
   proceedings.neurips.cc、proceedings.mlr.press），今年和去年的论文集都看；新论文按 AI Infra 主题关键词初筛
   （MLSys 全是相关论文，不筛），进入 `state/venues.json` 的待处理队列
2. 每天最多给 60 篇补摘要、做摘要打分，低于「阈值 - 1」的直接结束；首次启用时队列有积压，会分几天消化
3. 摘要分最高的几篇先按标题查 arXiv：有同名论文的交给 arXiv 流程，这里不重复推
4. 其余下载论文集里的 PDF 读全文打分（必须读完全文才能入选）；PDF 还没放出的隔 7 天再试，最多 4 次
5. 全文分达到所在方向阈值的进日报「📚 会议新论文」一节，每天最多 3 篇；链接指向论文集页面

dblp 和 OpenReview 的 API 现在都有人机验证，ACM 论文库（SOSP / EuroSys / ASPLOS）有 Cloudflare 拦截，所以暂不支持；
ICLR 只在 OpenReview 上发布，也暂时没有来源。会议列表在 `[[venues.sources]]` 里增删，`--no-venues` 可以临时跳过。

## 快速开始

只需 Python 3.11+（除可选的 PDF 解析外，全部用标准库）：

```bash
pip install pypdf        # 可选：让 HTML 缺失的论文走 PDF 回退（Actions 里会自动安装）
```

```bash
git clone https://github.com/wianger/arxiv-digest.git
cd arxiv-digest

# 1) 先只抓取+打分+渲染，不推送（无 key 时走关键词兜底打分）
python daily.py --dry-run

# 2) 本地真实推送：复制凭据模板
cp .env.example .env
#    填 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / SMTP_PASSWORD（可只填一个渠道）

# 3) 跑一次完整流程
python daily.py
```

常用参数：

| 参数 | 作用 |
|---|---|
| `--dry-run` | 只抓取+打分+渲染；生成 `output/preview-email.html` 便于预览 |
| `--force` | 忽略「已读」记录，重新评估全部候选 |
| `--min-score 6.5` | 临时覆盖分数线（不修改配置） |
| `--no-deep-read` | 跳过全文深读（调试用：必须读完全文才能入选，所以这种运行不会有论文入选） |
| `--dump candidates.json` | 导出所有候选的分数与深读结论，用来校准 prompt |
| `--get-chat-id` | 从 bot 消息里自动查出 Telegram chat_id |
| `--refresh-must-read` | 立即用 LLM 生成一批新的「领域必读」条目并写回 `must_read_auto.toml` |
| `--calibrate` | 按历史分数分布输出不同阈值的每日篇数 + 建议分数线 |
| `--apply-calibration` | 立即执行一次自动校准（忽略 min_days / 间隔限制） |
| `--regression` | 跑金标准回归集，检测评分 prompt/模型漂移（漂移时 TG 告警） |
| `--update-baseline` | 回归后把当前分数写回 `golden_set.json` 作为新基线 |
| `--weekly` | 立即生成并发送周报（`--dry-run` 只预览） |
| `--channels telegram` | 临时只推某个渠道（本地测试用，可逗号分隔多个） |
| `--suggest-keywords` | 根据点赞反馈建议可补充的 topic 关键词（只建议，不改配置） |

## 配置

全部配置集中在 [`config.toml`](config.toml)：

```toml
[settings]
lookback_hours = 96        # 抓取时间窗：容忍 arXiv API 索引延迟 1~3 天（seen 去重防重复）
min_pick_score = 8.0       # 分数线：达到的全部保留（用 --calibrate 自动校准）
max_daily_picks = 5        # 安全上限（0 = 不限数量）
fallback_to_best = true    # 没论文达标时仍推当天最高分的 1 篇，并在日报里说明
push_dedup_days = 30       # 同一篇论文 N 天内绝不重复推送（--force 也生效）

[llm]                      # 任何 OpenAI 兼容接口
provider = "deepseek"
model = "deepseek-flash"
retries = 3                # 单次调用失败重试次数
retry_backoff_seconds = 2

[deep_read]                # 全文深读
enabled = true
top_n = 12                 # 深读摘要分前 12 篇
max_chars = 16000          # 每篇节选长度（前 72% 正文 + 尾 28% 结论/局限）

[must_read]                # 领域必读轮播
enabled = true
per_digest = 1
file = "must_read.toml"

[feedback]                 # 读完反馈闭环
enabled = true
ack = true                       # 记录后回一条确认消息
update_interests = true          # 反馈攒够后自动更新 interests.md 自动区块
min_feedback_for_summary = 3
lookback_days = 30
repo = "wianger/arxiv-digest"    # 邮件「👍/👎」按钮创建的 Issue 仓库
weight_learning = true           # 主题/标签权重学习
min_feedback_for_weights = 3
max_topic_weight = 0.5
max_tag_weight = 0.3
auto_profile = true              # 自动补充关键词到 keywords_auto.toml
auto_keywords_max_per_topic = 2

[signals]                  # 会议接收小幅加分（Semantic Scholar 对新论文意义不大，默认关）
venue_boost = true
s2_enabled = false
max_total_boost = 0.6

[weekly]                   # 周日周报
lookback_days = 7

[email]                    # 邮件配图
figures = true
max_figures = 2
max_image_bytes = 2600000
min_figure_width = 260
max_figure_width = 1100     # 有 Pillow 时压缩到该宽度
jpeg_quality = 82

[calibration]              # 阈值自动校准
auto = true
window_days = 14
min_days = 7
target_per_day = 3.0
max_step = 0.3
min_interval_days = 3
feedback_max_bias = 0.2          # 反馈学习对阈值的最大偏置

[delivery]
channels = ["telegram", "smtp"]

[ai]                       # AI 前沿独立板块（与 AI Infra 分开评分 / 阈值 / 名额）
enabled = true
min_pick_score = 8.0
max_daily_picks = 3
deep_read_top_n = 8
interests_file = "interests_ai.md"
```

主题（可多段，默认覆盖整个 AI Infra；带 `section = "ai"` 的主题归入 AI 前沿板块）：

```toml
[[topics]]
name = "LLM Serving & Inference"
arxiv_categories = ["cs.DC", "cs.LG", "cs.AI", "cs.PF", "cs.NI", "cs.AR"]
keywords = ["LLM serving", "KV cache", "PagedAttention", "speculative decoding", ...]

[[topics]]
name = "Training & Distributed Systems"
arxiv_categories = ["cs.DC", "cs.LG", "cs.AI", "cs.PF", "cs.NI"]
keywords = ["distributed training", "tensor parallelism", "all-reduce", "RDMA", ...]

# 通用 AI（进入「AI 前沿」板块，独立评分）
[[topics]]
name = "LLM, Agents & Reasoning"
section = "ai"
arxiv_categories = ["cs.CL", "cs.AI", "cs.LG", "cs.MA"]
keywords = ["LLM agent", "tool use", "reasoning", "long context", "evaluation", ...]

[[topics]]
name = "AI Compiler & Kernels"
arxiv_categories = ["cs.PL", "cs.AR", "cs.DC", "cs.MS", "cs.LG"]
keywords = ["MLIR", "TVM", "Triton", "LLVM", "codegen", "kernel fusion", ...]

[[topics]]
name = "Agent Runtime & Sandbox"
arxiv_categories = ["cs.OS", "cs.DC", "cs.CR", "cs.SE", "cs.AI"]
keywords = ["agent sandbox", "microVM", "gVisor", "seccomp", "checkpoint", ...]

[[topics]]
name = "GPU & Accelerator Systems"
arxiv_categories = ["cs.AR", "cs.DC", "cs.ET", "cs.PF", "cs.OS"]
keywords = ["GPU memory", "HBM", "tensor core", "CXL", "chiplet", ...]

[[topics]]
name = "Storage, Network & Data Infra"
arxiv_categories = ["cs.DC", "cs.NI", "cs.OS", "cs.DB", "cs.LG"]
keywords = ["GPU direct storage", "RDMA", "tiered storage", "network fabric", ...]
```

### 领域必读清单

[`must_read.toml`](must_read.toml) 内置了 27 条 AI Infra 方向的经典资源（论文 / 博客 / 工具 / 新闻源，
覆盖推理、训练、编译器、GPU、agent 运行时、存储与网络），
每天按文件顺序轮播 1 条，轮完自动从头开始。想加自己的清单直接追加：

```toml
[[items]]
title = "TVM: An Automated End-to-End Optimizing Compiler for Deep Learning (OSDI'18)"
url = "https://arxiv.org/abs/1802.04799"
kind = "paper"          # paper | blog | news | tool
topic = "AI Compiler"
reading = "~50 min"
why = "AI 编译器的起点：计算图与 schedule 分离，后续 Ansor/AutoTVM 生态的共同祖先。"
```

**清单会自动更新**：当一轮轮播完（默认约 27 天）或按每日模式，脚本会让 LLM 生成一批新的必读候选，
**逐条校验 URL 可访问性**（挡掉模型编造的链接）、按 URL 去重、再做**标题主题去重**（避免「TVM 论文 + TVM 文档」这类重复），
然后写入 `must_read_auto.toml`；工作流会自动把该文件提交回仓库。手写的 `must_read.toml` 永远不被改动。

```toml
[must_read]
refresh_mode = "exhausted"   # off | exhausted（轮完自动补）| daily（每天补）
refresh_batch = 6            # exhausted 模式下一轮补充几条
refresh_daily_count = 1      # daily 模式每天新增几条
```

想立刻手动更新一批：`python daily.py --refresh-must-read`（会打印新增条目和链接）。

## 输出长什么样

**Telegram**：1 条概览 + 每篇论文 1 张「可扫读卡片」：标题加粗可点、一句话结论、详情收进 Telegram **可展开引用块**
（点开看机制 / 实验 / 局限），底部固定 arXiv / PDF / 代码链接；有架构图的论文直接发**带图卡片**（图片 + 精简 caption）。

**邮件**：每篇论文一张完整卡片（渐变页头 + 首选高亮 + **系统架构/概览图** + 详细介绍 + 绿色实验数据块 + 橙色局限 + 标签 + 按钮），最后附「领域必读」卡片与统计页脚。配图从 arXiv HTML 的 figure 里自动挑选，以 CID 内嵌（不依赖外链加载）。

**双板块**：同时有 AI Infra 与 AI 前沿入选时，邮件/TG/归档会分两个板块（🧱 AI Infra / 🧠 AI 前沿），各板块有自己的标题、达标统计与「精选」分组；只有一边有论文时保持原来的单板块样式。

**归档**：`output/YYYY-MM-DD.md` 同步写入仓库，形成可检索的论文时间线。

### 论文库（papers/）

每篇入选论文还会单独归档成一个页面，方便回溯和检索：

```
papers/
├── index.md              # 全量索引：日期 / 分数 / 主题 / 标题链接 / 一句话结论
├── 2611.34615.md         # 单篇页面：详细信息 + 机制 / 实验 / 局限 + arXiv/PDF/代码链接
├── 2611.32954.md
└── figures/              # 新推送论文的架构图（有配图时自动保存，~100KB/张）
    └── 2611.34615.jpg
```

- 每天推送成功后自动生成，随 workflow 提交；
- 历史论文可用 `python tools/backfill_papers.py` 从 `output/*.md` 回填；
- 不存 PDF 全文（只存链接），避免仓库膨胀与版权问题。

## 反馈闭环（TG → 兴趣画像）

TG 上每篇论文是独立消息，你可以直接对它反馈：

| 操作 | 效果 |
|---|---|
| 回复 `+` / `👍` / `/good` / `/more` | 记为「喜欢」，后续多推类似方向 |
| 回复 `-` / `👎` / `/bad` / `/less` | 记为「不喜欢」，后续降权 |
| 回复 `/read` | 记录已读 |
| 回复 `/good 2610.26501` | 不引用消息，直接按 arXiv id 反馈 |
| 对消息加 👍 / 👎 表情 | 同样记录（Telegram 表情更新） |
| 回复其他文字 | 由模型判断态度（喜欢 / 不喜欢 / 中性）并提取理由（如「太浅」），原文保留；中性的记为备注 |

每次跑日报前都会先收集一次反馈（Telegram 只保留未拉取的消息 24 小时，GitHub 自带定时器不可靠，
日报的触发最稳），`feedback.yml` 另外每 6 小时收集一次（`python daily.py --collect-feedback`）。
原始记录存在 `state/feedback.json`。收集后 bot 会逐条回复「记为 👍 / 👎 / 备注」，记错了回复 `/good` 或 `/bad` 更正。
回复里提取出的理由会按分项归类（「太浅」→ 机制 / 洞察项，「仅模拟」「缺 baseline」→ 实验项，「不相关」→ 契合项，「没新意」→ 新意项），
同一类理由在近 30 天出现 2 次以上（`feedback.calibration_min_count`），就在打分提示词里加一条该分项从严 / 可适当给高的校准说明。
反馈有两种生效方式：

1. **实时参与打分**：最近 30 天的点赞/差评会以 `__FEEDBACK__` 注入摘要评分和全文深读的提示词；
2. **更新兴趣画像**：新增反馈达到阈值（默认 3 条）后，LLM 会把偏好总结进 `interests.md` 的
   `<!-- AUTO-FEEDBACK -->` 自动区块——只改这个带标记的区块，你手写的画像内容不会被覆盖。

手动执行：

```bash
python daily.py --collect-feedback     # 拉取 TG 反馈 + GitHub Issue 反馈（会回一条"已记录 N 条"确认）
python daily.py --refresh-interests    # 立即根据反馈重写兴趣画像的自动区块
python daily.py --weekly               # 立即生成并发送周报（加 --dry-run 只预览）
```

**主题/标签权重**：反馈攒够 `min_feedback_for_weights`（默认 3 条）后，按 topic/tag 的点赞率给论文分数做可解释微调
（单项上限 `max_topic_weight` / `max_tag_weight`），比只靠提示词更稳定。

**多源信号**：`comment` 里出现 OSDI/SOSP/ASPLOS/MLSys/PLDI/CGO/ATC 等顶会名 +0.3（按主办方区分 ATC 新旧名称）；Semantic Scholar 引用数少量加分（缓存到
`state/s2_cache.json`，对当天新论文一般为 0，默认关闭 `s2_enabled`）。这些只做小幅校准，排序仍以全文深读为主。

**周日周报**：`weekly.yml` 每周日 10:00 把最近 7 天的入选论文、反馈、必读轮播汇总，LLM 生成
「本周方向 / 值得回看 / 下周留意」，TG + 邮件各一份。

## 评分机制的自我迭代

系统有 4 个自动闭环，不需要人工改 prompt 就能逐步校准：

| 闭环 | 触发 | 做了什么 |
|---|---|---|
| **反馈 → 阈值** | 每次自动校准（需 ≥3 条反馈） | 点赞多则阈值略降、差评多则略升（偏置 ≤ `feedback_max_bias`），与分数分布建议叠加 |
| **反馈 → 关键词** | `feedback.yml` 每次收集到新反馈 | 从点赞论文的标题/标签学候选词，写入 `keywords_auto.toml`（每主题每次 ≤2 个，自动合并进检索，不改 `config.toml`） |
| **周报自检** | 每周日周报 | 统计无达标天数 / 主题占比 / 反馈量，LLM 给出"阈值偏严/偏松、主题失衡、反馈不足"的审计建议，存档 `state/self_check.json` |
| **金标准回归** | 每月 1 号 / 手动 | 固定 29 篇（20 篇历史入选 + 6 篇 AI Infra 经典锚点 + 3 篇 AI 经典锚点）重跑全文深读评分，与 `golden_set.json` 基线对比：平均偏差 >0.6 或单篇 >1.2 → TG 告警 + Actions 失败；锚点还带硬下限 `floor`，低于下限直接判漂移（防止 MLIR 这类基础设施经典被评低） |

更新回归基线（确认 prompt/模型变动是有意的之后）：

```bash
python daily.py --regression --update-baseline
```

> 反馈类闭环需要实际使用反馈（👍/回复 `/good`）才有效；0 条反馈时只有阈值校准、周报自检、金标准回归在工作。

## 评分与个性化

评分由兴趣画像 + 提示词定义的 4 个维度驱动，**两个板块各有一套画像和 rubric**：

**🧱 AI Infra**（[`interests.md`](interests.md)）：

1. **系统机制洞察 40%** — 是否提出了可迁移的底层机制
2. **方向契合 25%** — 整个 AI Infra：LLM serving、分布式训练、编译/kernel、GPU/加速器、agent runtime/沙箱、存储/网络
3. **实验可信 20%** — 真实系统测量、baseline、ablation
4. **新意 15%** — 相对已有工作的实质增量

明确降分的：上层编排框架、prompt 工程、纯 benchmark 排行、没有真实测量的 "novel framework"。
基础设施类例外：IR/编译器/运行时抽象类工作若提出被广泛采用的机制，允许缺硬件测量也给 8+。

**🧠 AI 前沿**（[`interests_ai.md`](interests_ai.md)）：

1. **核心洞察 40%** — 新问题/新机制/新理解，可迁移的 insight
2. **重要性 25%** — 对 AI 领域的影响；跟风改进降分
3. **实验与证据 20%** — 强 baseline、消融、可复现；纯刷榜降分
4. **新意 15%** — 相对已有工作的实质增量

明确降分的：prompt 工程小技巧、角色扮演、纯应用 demo、无实质增量的多智能体拼接。
两个板块的分数不可直接比较（rubric 不同），各自按自己的阈值选片。

**精读分项打分**：精读时模型按上面 4 项分别打分（0-10，每项附一句引用正文的依据，有分档锚点），
总分由程序按权重计算；上面「明确降分」的情况作为红旗项让模型勾选，命中任意一项总分封顶 5 分。
分项、权重、锚点、红旗项都定义在 `arxiv_digest/rubric.py`，提示词里的说明由它生成。
模型自己的整体印象分保存在 `model_score` 里，只用于对照。邮件和 TG 每篇论文下面显示分项条形，
论文库页面（`papers/<id>.md`）有评分细则表，并在页尾嵌一段结构化卡片（HTML 注释里的 JSON）供程序读取。
摘要粗筛仍是模型直接给一个分。

**减少偏差**：精读时送给模型的全文节选会隐去摘要之前的作者、机构、通讯作者和邮箱（`deep_read.blind_authors`），减少名气偏见。
精读分离入选阈值不超过 0.3 的论文会再用 0.7 的温度打 2 次分，3 次取中位数（`deep_read.revote_*`），减少一次性波动导致的入选 / 落选。
命中红旗的论文记在 `state/red_flags.json`（含封顶前的分数），周报里有「本周红旗」一节，方便核对判得准不准。

**调优方式**（按效果排序）：

1. 改 [`interests.md`](interests.md) —— 把你现在做什么、讨厌什么都写进去，比改代码有效；
2. 改 `SYSTEM_PROMPT` / `DEEP_READ_PROMPT`（`arxiv_digest/prompts.py` 里的提示词）；
3. 校准分数线：`python daily.py --calibrate` 看建议，或让自动校准接管（见下）；
4. `--min-score` 临时试跑，不用改配置。

### 阈值自动校准

`[calibration]` 默认开启：每天运行前根据最近 `window_days=14` 天的深读分数分布，找平均篇数最接近
`target_per_day` 的阈值，并自动写回 `config.toml`（工作流提交，TG 收到「⚙️ 阈值自动校准」通知）。
注意分数是离散的（大量论文正好 8.2），若目标落在分数跳变区间（例如 8.2→2.7 篇、8.5→0.8 篇之间），
校准会找不到更优阈值而保持不动——所以 `target_per_day` 应选在可达的档位附近（当前 8.0 ≈ 2~3 篇/天）。

保护措施（避免每天抖动）：

| 参数 | 作用 |
|---|---|
| `min_days = 7` | 至少 7 天历史数据才允许调整 |
| `min_interval_days = 3` | 两次调整至少间隔 3 天 |
| `max_step = 0.3` | 单次最多调 0.3 |
| `tolerance = 0.8` | 当前平均篇数与目标差距 ≤0.8 就不动 |
| `hysteresis = 0.3` | 调整带来的收益必须大于该值，否则不调 |
| `min_threshold / max_threshold` | 阈值安全范围 6.5 ~ 8.8 |

手动控制：`python daily.py --calibrate` 只查看建议；`python daily.py --apply-calibration` 立即执行一次（忽略间隔限制）。

## 部署

### GitHub Actions（推荐，已内置）

1. Fork / clone 本仓库，把 `config.toml` 的邮箱、主题、必读清单改成自己的；
2. 仓库 `Settings → Secrets and variables → Actions` 添加：

| Secret | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | LLM 摘要打分 + 全文深读（可选，不填走关键词兜底） |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Telegram 推送 |
| `SMTP_PASSWORD` | 邮件推送（QQ/163 邮箱的 16 位授权码） |

3. daily 在 UTC `00:30 / 02:30 / 04:30` 三个时间点各触发一次（北京时间 08:30 / 10:30 / 12:30），
   脚本用 `--only-if-missed` 保证当天只成功跑一次——GitHub 免费/私有仓库的 schedule **可能被延迟数小时**，
   多时间点是兜底；`feedback.yml` 每 6 小时收集反馈；`retry.yml` 北京时间 13:30 再检查一次；
   `weekly.yml` 每周日北京时间 10:00 发周报；
4. 首次验证：`Actions → arXiv daily digest → Run workflow`（可勾 `dry_run` 只验证不发）。

### 外部定时器（cron-job.org，免费）

GitHub 免费/私有仓库的 `schedule` 可能被延迟数小时（实测 3~5 小时）。推荐用 **cron-job.org**（完全免费、无需信用卡、
不限 job 数量、最小间隔 1 分钟、支持自定义 Header / POST Body / 时区 / 失败邮件通知，
见 [官网](https://cron-job.org/en/) 与 [FAQ](https://cron-job.org/en/faq/)）在 08:30 直接调 GitHub API 触发
`workflow_dispatch`。`daily.yml` 内部有 `--only-if-missed`，当天已跑过会自动跳过，不会重复推送。

**准备（只需两件事）**

1. GitHub 创建 **fine-grained PAT**：`Settings → Developer settings → Fine-grained tokens`，
   仓库只选 `wianger/arxiv-digest`，权限 `Actions: Read and write`，建议 90 天有效期；
2. [cron-job.org 注册](https://console.cron-job.org/signup)（免费，邮箱验证）→ `Settings` 里生成 **API Key**。

**方式 A：一条命令创建（用 cron-job.org REST API）**

```bash
# 先预览配置（不联网）
python tools/setup-cronjob.py --dry-run --token github_pat_xxx
# 真正创建：每天 08:30 Asia/Shanghai，POST 到 GitHub dispatch 接口
CRONJOB_API_KEY=xxx GITHUB_DISPATCH_TOKEN=github_pat_xxx python tools/setup-cronjob.py
# 查看 / 删除
CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --list
CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --delete <jobId>
```

**方式 B：在 cron-job.org 网页手动创建**

| 字段 | 值 |
|---|---|
| URL | `https://api.github.com/repos/wianger/arxiv-digest/actions/workflows/daily.yml/dispatches` |
| Method | `POST` |
| Header | `Authorization: Bearer <PAT>`、`Accept: application/vnd.github+json`、`Content-Type: application/json` |
| Body | `{"ref":"main"}` |
| 时间 | 每天 `08:30`，时区 `Asia/Shanghai` |
| 通知 | 开启失败邮件通知（+ 恢复通知） |

保存后点 **Test run**：成功应返回 `HTTP 204`，随后在 GitHub Actions 里能看到一次 `workflow_dispatch` 运行
（若当天已跑过，会显示 `[补跑] 今天已经成功运行过，跳过`）。

> ⚠️ PAT 过期后 job 会 401 失败（cron-job.org 会发邮件提醒）；token 只授予本仓库 Actions 写权限，随时可 revoke。

### Windows 本机

任务计划程序 → 每天 08:30 → 程序 `python`，参数 `C:\path\to\daily.py`，起始位置 `C:\path\to\arxiv-digest`。
也可以直接运行 `tools/trigger-daily.ps1` 手动触发云端日报（需本机 `gh` 已登录）。

### VPS / cron

```cron
30 0 * * * cd /opt/arxiv-digest && /usr/bin/python3 daily.py >> /var/log/arxiv-digest.log 2>&1
```

## 常见问题

**成本多少？**
覆盖整个 AI Infra + AI 前沿后，每天约 **600~900 篇摘要初筛**（~15 万 token）+ 20 篇左右全文深读，DeepSeek 约 **¥0.6~1.0/天**。
想省钱可以调小 `lookback_hours`（96→48）、`max_results_per_topic`（200→100）、`[ai] max_daily_picks` / `deep_read_top_n`、
`deep_read.top_n` 或 `deep_read.max_chars`；只跟窄主题时成本会回到 ¥0.2~0.4/天。

**会被 arXiv 限流吗？**
脚本对 API 请求间隔 3.5s、HTML 抓取每篇间隔 1.2s，并对 429 按 `Retry-After` 退避重试；
重试仍失败会自动回退到 **arXiv 官方分类 RSS**（本地做关键词过滤），不会因为一次限流就断更。
所有主题都抓取失败时会给你发一条 TG 告警并以非 0 退出，方便在 Actions 里发现。请不要把 `top_n` 调得过高或在同一小时反复跑 `--force`。

**为什么同一篇论文的分数会跳（一会达标一会不达标）？**
实测同一 prompt、temperature=0 时 DeepSeek 输出是稳定的（连续多次 8.2 完全一致），跳变主要来自三处：

1. **摘要分 vs 全文深读分**：深读只覆盖摘要分前 N 名；一篇论文在 A 次运行进了深读（8.2），另一次被挤出前 12（只剩摘要粗分 7.6）→ 看起来"跳了 0.6 分"；
2. **提示词上下文变了**：`interests.md` 或反馈注入一改，评分会整体漂移 0.2~0.6；
3. **阈值在变**：自动校准或 `--min-score` 切换会让同一个分数一会达标、一会不达标；
4. **候选来源在变**：arXiv API 被限流走 RSS 回退时，RSS 里混有 `replace`（旧论文修订版），
   会把候选集换成另一批论文（已默认过滤 `replace`，见 `rss_include_replace`）。

正常运营时每篇论文只会评分一次（`seen.json` 去重），不会重复出现。为进一步减少抖动，已加：
`[deep_read] boundary_band = 0.4` —— 摘要分在阈值 ±0.4 内的论文也会补读全文（最多 `boundary_extra` 篇），
让"是否达标"尽量由全文深读分决定；摘要打分也改为按 arXiv id 排序分批，批内邻居不再随抓取顺序变化。

**同一篇论文会被重复推送吗？**
不会：`state/pushed.json` 记录每篇论文的推送日期，`push_dedup_days`（默认 30 天）内**绝不重复推送**，
即使手动 `--force` 重跑也会被过滤掉（可能因此只剩必读日报）。`state/seen.json` 另有一层 365 天的去重。

**为什么今天没有达标论文也会收到推送？**
不会断更：即使没有论文达到分数线，也会推 **1 篇当天最高分**的并注明「今日最高 X 分（未达 Y 分线），仅供参考」；
即使当天没有新论文，也会发一封只有「领域必读」的日报。想严格只看达标论文：
把 `fallback_to_best` 改成 `false`（此时 0 篇达标就只发必读日报）。
想看宽松一些：临时 `--min-score 7.0`，或调 `[calibration] target_per_day`。

**为什么周日/节假日可能没有新论文？**
arXiv 只在周日到周四晚上（美东时间）公告新一批，周末不公告，所以**周日晨跑通常拿不到新论文**——这是正常情况，
不是抓取失败：脚本会正常发出「领域必读」日报并记为成功。如果只是**公告/索引延迟**（例如当天 08:30 还没更新），
脚本会先发必读日报，并在后续时间点（10:30 / 12:30 的 cron 与 retry）**自动重查**：一旦论文出现就补发完整日报，
不会重复发必读。抓取窗口默认 **96h**（`lookback_hours`），专门容忍 arXiv 索引比公告晚 1~3 天的情况，
否则那些"晚出现"的论文会被滚动窗口永久漏掉；周一还会用 `weekend_lookback_hours` 兜底，漏跑按间隔扩窗（上限 120h）。

**每篇论文都读全文吗？**
只对摘要分前 `top_n`（默认 12）篇读全文（arXiv HTML，缺失则 PDF 回退）；入选阈值的一定是深读过的（保证详细介绍质量），其余只用摘要分参与排序。

**LLM 挂了会怎样？**
每次调用失败会自动重试（默认 3 次、指数退避）；某批摘要打分失败会降级为关键词兜底分；
全文深读连续失败 3 次会停止剩余深读；没读成全文的论文当天不入选、下次运行重试。若当天没有任何论文深读成功，只推送「领域必读」。
所有推送渠道都失败时会发 TG 告警并以非 0 退出（Actions 标红），状态仍会提交，不会重复推送。

**邮件里的配图没显示？**
配图是 CID 内嵌的（不用外链），部分客户端默认会折叠图片，点一下「显示图片」即可；如果某篇论文没有配图，通常是因为
arXiv HTML 里没有合适的架构/概览图（caption 关键词或尺寸不达标会被过滤），或该论文只有 PDF 回退。

**取不到 HTML 全文怎么办？**
依次尝试 ar5iv 和 pypdf 抽 PDF 文本；都取不到时该篇当天不入选，下次运行重试（仍在 lookback 窗口内）。
本地运行时记得 `pip install pypdf`，否则 PDF 回退不可用（日志会提示）。

**邮件进垃圾箱 / 被退信？**
海外 IP 发国内邮箱有风控概率；建议同时开 Telegram 通道，并把发件人加入白名单。

**GitHub Actions 会自己停吗？**
仓库 60 天无活动会自动停用 schedule；本 workflow 每天回写 `state/` 和 `output/`，通常能保持活跃。若发现断更，Actions 页面点 Enable 即可。

**某天没收到推送怎么办？**
先看 Actions 页面当天的 run 是否失败；`retry.yml` 会在北京时间 13:30 自动补跑一次，仍失败会发 TG 告警。
手动补跑：`Actions → Digest retry → Run workflow`。

**论文全文会不会被上传到别处？**
只在本地/你的 Actions runner 上抓取，发给配置的 LLM API（默认 DeepSeek）做评分，没有第三方中间服务。

## Roadmap

- [x] 读完反馈闭环（TG 回复 / 👍 调整兴趣画像）
- [x] 邮件内反馈（GitHub Issue 一键 👍/👎）
- [x] 主题/标签反馈权重学习
- [x] 引用数 / 会议接收信号加权
- [x] 周日周报：本周方向 / 值得回看 / 下周留意
- [ ] GitHub Pages 自动发布论文时间线

## 项目结构

```
arxiv-digest/
├── daily.py                  # 命令行入口（Actions 都调用它；也可 python -m arxiv_digest）
├── arxiv_digest/             # 实现代码
│   ├── cli.py                #   参数解析 + 各个子命令
│   ├── pipeline.py           #   每日主流程，按阶段拆成函数：抓取 → 去重 → 打分 → 深读 → 信号 → 选片 → 渲染 → 推送 → 记录
│   ├── config_check.py       #   启动时校验 config.toml（类型 / 取值错误直接退出，拼错的字段给出提示）
│   ├── core.py               #   路径、日志、配置、HTTP、日期、分阶段计时
│   ├── store.py              #   状态文件读写（版本、迁移、原子写入、损坏检测）
│   ├── fetch.py              #   arXiv API / RSS、Hugging Face Daily
│   ├── llm.py                #   LLM 调用、重试、JSON 重写、运行时间预算、用量统计
│   ├── pricing.py            #   DeepSeek 官方价格与分时段计价（运行时查询）
│   ├── prompts.py            #   打分 / 深读提示词
│   ├── rubric.py             #   精读分项细则、加权总分、红旗项、论文卡片
│   ├── scoring.py            #   摘要批量打分、关键词兜底、排序
│   ├── fulltext.py           #   全文抽取（arXiv HTML / ar5iv / PDF）、配图、深读与缓存
│   ├── signals.py            #   会议录用、Semantic Scholar 信号
│   ├── venues.py             #   会议官方论文集（USENIX / MLSys / NeurIPS / PMLR）：列表解析、队列、arXiv 查重
│   ├── interests.py          #   兴趣画像、领域必读清单
│   ├── feedback.py           #   TG / Issue 反馈、反馈权重、画像更新
│   ├── calibration.py        #   分数线自动校准
│   ├── archive.py            #   推送记录、papers/ 论文库
│   ├── render/               #   渲染：common / digest_md（Markdown）/ telegram / email_html
│   ├── delivery.py           #   各推送渠道
│   ├── weekly.py             #   周报
│   └── regression.py         #   金标准评分回归
├── config.toml               # 主题 / LLM / 深读 / 必读 / 推送 / 选片
├── interests.md              # AI Infra 兴趣画像（喂给 LLM）
├── interests_ai.md           # AI 前沿兴趣画像（独立板块用）
├── must_read.toml            # 领域必读手写清单（每日轮播）
├── must_read_auto.toml       # LLM 自动补充的必读清单（自动刷新/提交）
├── keywords_auto.toml        # 反馈自动补充的关键词（自动维护）
├── golden_set.json           # 评分回归金标准集（29 篇含经典锚点 + floor）
├── tests/                    # 单元 / 集成测试（不联网），按模块分文件；公共工具在 tests/helpers.py
├── docs/preview-email.png    # 邮件效果图（桌面端）
├── docs/preview-email-mobile.png # 邮件效果图（手机端）
├── tools/screenshot.mjs     # 用 CDP 按真实移动端视口截图（验证响应式邮件）
├── tools/trigger-daily.ps1  # 手动触发：调 GitHub API 立即跑一次日报（可选）
├── tools/setup-cronjob.py   # 用 cron-job.org REST API 创建外部定时任务
├── tools/backfill_papers.py # 从历史日报回填 papers/ 论文库
├── tools/backfill_figures.py # 把归档页配图改为 arXiv 图片地址
├── tools/compare_thinking.py # 回归集上对比精读开 / 关思考模式
├── papers/index.md          # 论文库索引（全量入选论文，自动维护）
├── papers/<arxiv-id>.md     # 单篇论文归档页（自动生成）
├── .github/workflows/        # daily.yml / retry.yml / weekly.yml / feedback.yml / regression.yml / ci.yml
├── .env.example              # 本地凭据模板（.env 不入库）
├── state/seen.json           # 已读记录（自动提交）
├── state/pushed.json         # 推送去重记录（30 天内不重复推同一篇）
├── state/feedback.json       # 反馈原始记录（自动提交）
├── state/digests.json        # 每日入选记录（周报数据源）
├── state/score_history.json  # 每日深读分数分布（阈值校准数据源）
├── state/calibration.json    # 自动校准记录（上次调整日期/阈值）
├── state/self_check.json     # 周报自检历史（每周评分机制体检）
├── state/regression.json     # 金标准回归历史（分数漂移记录）
├── state/profile_suggestions.json # 反馈学习画像建议（审计用）
├── state/s2_cache.json       # Semantic Scholar 信号缓存
├── state/tg_messages.json    # TG 消息 ↔ 论文映射（自动提交，用于回复定位）
├── state/venues.json         # 会议论文队列（列表检查时间、待处理论文、已处理结果）
└── output/YYYY-MM-DD.md      # 每日日报归档（weekly-*.md 为周报）
```

## 开发

```bash
pip install ruff==0.17.6
ruff check .                              # 代码检查（规则见 pyproject.toml）
python -m unittest discover -s tests      # 测试，不联网；支持 Python 3.11+
```

CI（`.github/workflows/ci.yml`）在每次推送和 PR 时跑 ruff 和 Python 3.11 / 3.12 两个版本的测试。

## Contributing

欢迎 Issue / PR，尤其是：

- 新的评分信号（引用、会议、作者历史）与提示词改进；
- 新的推送渠道（目前 7 个，新增渠道只需在 `CHANNELS` 里加一个约 20 行的函数）；
- 新的论文抓取源（Semantic Scholar、OpenReview 等）；
- `must_read.toml` 里补充你认为必读的资源。

提交前请跑：`python -m unittest discover -s tests -v`。
`tests/test_e2e.py` 是主流程的端到端快照测试：用假的 arXiv / LLM / 推送把十几种运行场景（dry-run、正式运行、同日重跑、
推送失败、无新论文、全部抓取失败等）完整跑一遍，与 `tests/fixtures/e2e_snapshot.json` 逐项比较。改了主流程、渲染或状态格式后它会失败，
确认变化符合预期后用 `ARXIV_DIGEST_UPDATE_SNAPSHOT=1 python -m unittest discover -s tests -p test_e2e.py` 重新生成快照，并一起提交。

## License

[MIT](LICENSE) © 2026 WANG YIHANG

## 致谢

- [arXiv API](https://info.arxiv.org/help/api/index.html) 与 [arXiv HTML](https://info.arxiv.org/help/html/index.html)
- [Hugging Face Daily Papers](https://huggingface.co/papers)（社区热度信号）
- [DeepSeek](https://www.deepseek.com/)（默认评分模型）
