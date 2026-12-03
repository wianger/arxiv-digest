# arXiv digest

> 每天从 arXiv 和会议论文集里挑出你关心方向上真正值得读的论文：摘要初筛，再**读完全文**按细则打分，
> 每篇入选论文都给出详细介绍，另附一条该领域的经典必读资源，推送到 Telegram 和邮箱。

[![CI](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml)
[![Daily digest](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#参与贡献)

<table>
<tr>
<td align="center" valign="top"><img src="docs/preview-email-mobile.png" width="300" alt="手机端邮件"><br><sub><b>手机端</b>（390px 渲染）</sub></td>
<td align="center" valign="top"><img src="docs/preview-email.png" width="470" alt="桌面端邮件"><br><sub><b>桌面端</b>（600px 卡片）</sub></td>
</tr>
</table>

## 目录

- [简介](#简介)
- [特性](#特性)
- [工作方式](#工作方式)
- [快速开始](#快速开始)
- [配置](#配置)
- [评分机制](#评分机制)
- [反馈与自我校准](#反馈与自我校准)
- [输出](#输出)
- [部署](#部署)
- [常见问题](#常见问题)
- [开发](#开发)
- [路线图](#路线图)
- [参与贡献](#参与贡献)
- [License](#license)
- [致谢](#致谢)

## 简介

arXiv 每天在 AI 相关分类里有上千篇新论文，摘要里全是 "we propose a novel framework"。
通用订阅服务没法按**你的研究品味**筛选，结果要么被淹没，要么漏掉真正相关的工作。

arXiv digest 的目标是**每天只读几篇真正值得读的论文，每篇都有读完正文才写得出的介绍**，其余交给规则和 LLM 过滤。
它面向 AI 系统 / AI Infra 方向的研究者和工程师，分两个独立板块：

- **🧱 AI Infra**：LLM 推理 / 服务系统、分布式训练、编译器与 kernel、GPU / 加速器、agent 运行时 / 沙箱、存储与网络；
- **🧠 AI 前沿**：LLM / agent / 推理、ML 方法与模型、多模态、RL、评估。

两个板块**分开评分、分开阈值、分开名额**，互不挤占。此外还会从 OSDI、NSDI、MLSys 等会议的官方论文集里补上
**不在 arXiv 上**的已录用论文，单独成节（📚 会议新论文）。

## 特性

**筛选与评分**

| | |
|---|---|
| 🎯 **主题驱动抓取** | arXiv API 按「分类 ∧ 关键词 ∧ 时间窗」检索并翻页，API 被限流时自动回退到分类 RSS；跨天去重 |
| 📚 **会议论文集** | USENIX（OSDI / NSDI / FAST / ATC）、MLSys、NeurIPS、ICML 的官方论文页，补上不在 arXiv 上的论文 |
| 🧪 **两阶段打分** | 摘要批量初筛 → 摘要分靠前和阈值附近的论文读全文，按分项细则打分；**必须读完全文才能入选** |
| 📏 **分项细则** | 4 个分项各有分档锚点，总分由程序加权计算；命中红旗项（上层编排、只有框架没有机制等）总分封顶 5 分 |
| ⚖️ **减少偏差** | 精读时隐去作者和机构；阈值附近多打两次取中位数；按论文 id 固定分批，避免批内邻居影响分数 |
| ♾️ **阈值制选片** | 达到分数线的全部保留；没有达标论文时推当天最高分的 1 篇并注明原因 |

**内容与推送**

| | |
|---|---|
| 📖 **每篇都详细介绍** | 要解决的问题、详细介绍、机制要点、实验数据、局限、对读者的启发、分项分数和依据 |
| 🎓 **领域必读** | 每天 1 条经典论文 / 博客 / 工具；清单轮完后由 LLM 补充，链接逐条校验可访问性 |
| 📬 **Telegram + 邮件** | TG 每篇一张可展开卡片（有架构图时发带图卡片）；邮件是移动端响应式 HTML，支持暗色模式 |
| 🖼️ **自动配图** | 从 arXiv HTML 的 figure 里挑架构 / 概览图，压缩后内嵌进邮件 |
| 🗂️ **论文库** | 每篇入选论文归档成 `papers/<id>.md`，索引按主题概览 + 按月归档 |
| 🗓️ **周报** | 每周日汇总本周入选、和上周对比、分项均分、红旗核对、反馈和运行情况 |
| 🚫 **不重复推送** | 30 天内同一篇论文不会再推，`--force` 重跑也一样 |

**反馈与运维**

| | |
|---|---|
| 🔁 **文字回复反馈** | 在 TG 里回复某篇论文的卡片，模型判断态度并提取理由，参与后续打分和兴趣画像 |
| 🧭 **自我校准** | 阈值按分数分布自动微调；反馈理由按分项汇总后调整打分提示词；每月金标准回归检测评分漂移 |
| 🛡️ **失败可见** | LLM 失败重试 + 降级；推送全部失败、工作流异常都发 TG 告警；当天失败自动补跑 |
| 🕗 **零服务器** | GitHub Actions 定时运行，LLM 费用约 ¥0.8/天（DeepSeek） |

## 工作方式

```
  config.toml               ① 抓取                        ② 去重 + 热度
  主题 / 分类 / 关键词  ───→  arXiv API（失败回退 RSS）  ───→  state/seen.json
                              每天约 1000 篇                Hugging Face 赞数
                                                                   │
                                                                   ▼
  interests.md              ③ 摘要初筛（LLM 批量打分）
  interests_ai.md           AI Infra / AI 前沿各一套画像和细则
                                                                   │  摘要分前 N 名 + 阈值附近的
                                                                   ▼
                            ④ 全文精读                     arXiv HTML → ar5iv → PDF
                            分项打分 + 红旗项 + 详细介绍     state/deep_cache.json
                                                                   │
  [[venues.sources]]        ⑤ 会议新论文                    官方论文集 → arXiv 查重 → PDF 全文
                            （见下文）                      state/venues.json
                                                                   │
  must_read.toml            ⑥ 选片 + 渲染 + 推送            Telegram / 邮件 / output/ / papers/
```

**全文从哪来。** arXiv 从 2023 年起为绝大多数论文生成官方 HTML（LaTeXML），保留章节结构和公式。
直接抓 `arxiv.org/html/<id>` 比 PDF 转 Markdown（marker / MinerU 等）快一个数量级，也没有双栏排版问题。
官方 HTML 缺失时依次尝试 **ar5iv**（arXiv Labs 的 HTML 转换）和 **PDF 文本抽取**（pypdfium2，失败时用 pypdf）。
都取不到的论文当天不入选，也不标记已读，下次运行重试；每篇的失败原因写进日志，周报里汇总。

**精读缓存。** 精读结果按「提示词 + 模型 + 思考模式 + 节选长度 + 论文版本」缓存在 `state/deep_cache.json`（保留 14 天），
补跑和 `--force` 重跑时不重复调用模型。

**分阶段耗时。** 每次运行结束打印一行 `[耗时]`（抓取 / 打分 / 精读 / 会议论文 / 推送等），周报里有一周汇总。

### 会议新论文

不少系统方向的好论文只发在会议论文集里，或者早就挂在 arXiv 上、错过了每天的抓取窗口。`[venues]` 打开后，每天跑完 arXiv 流程再处理会议论文：

1. 各会议的列表每 7 天重抓一次，今年和去年的都看。新论文按 AI Infra 主题关键词初筛（MLSys 全是相关论文，不筛），
   进入 `state/venues.json` 的待处理队列；

   | 来源 | 会议 | 全文 |
   |---|---|---|
   | 会议官方论文页 | OSDI / NSDI / FAST / ATC、MLSys、NeurIPS、ICML | 论文集里的 PDF |
   | [csconf-papers](https://github.com/RealZST/csconf-papers)（每月从 DBLP 同步） | SOSP / EuroSys / ASPLOS / SIGCOMM | 对应的 arXiv 版本；ACM 的 PDF 程序下载不了，没有 arXiv 版本的读不了 |

2. 每天最多给 60 篇补摘要、做摘要打分，各会议轮流取；低于「阈值 - 0.5」的直接结束；
3. 摘要分最高的 8 篇读全文打分（同样必须读完全文才能入选）。arXiv 流程已经评过的不重复评；读不到全文的隔 7 天再试，最多 4 次；
   排队超过 14 天的放弃；
4. 达到所在板块阈值的进日报「📚 会议新论文」一节，每天最多 3 篇；
5. 周末等没有新 arXiv 论文的日子，处理量放大 3 倍，用来消化首次启用时的积压。

ICLR 只在 OpenReview 上发布，而 OpenReview 有人机验证，因此没有来源。会议列表在 `[[venues.sources]]` 里增删，`--no-venues` 临时跳过。

## 快速开始

需要 Python 3.11+。除可选的 PDF 解析和图片压缩外，只用标准库。

```bash
git clone https://github.com/wianger/arxiv-digest.git
cd arxiv-digest
pip install pypdfium2 pillow    # 可选：PDF 全文回退（会议论文需要）/ 配图压缩；Actions 里会自动安装

# 1) 只抓取 + 打分 + 渲染，不推送、不写状态（没有 LLM key 时用关键词兜底分）
python daily.py --dry-run

# 2) 填写凭据（DEEPSEEK_API_KEY / TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / SMTP_PASSWORD，推送渠道可只填一个）
cp .env.example .env

# 3) 跑一次完整流程
python daily.py
```

### 命令行参数

| 参数 | 作用 |
|---|---|
| `--dry-run` | 只抓取、打分、渲染，生成 `output/preview-email.html` 预览；不推送、不写状态，也不读已读记录 |
| `--force` | 忽略已读记录，重新评估全部候选（30 天内推送过的论文仍不会再推） |
| `--min-score 7.5` | 临时覆盖分数线，不改配置 |
| `--no-deep-read` | 跳过全文精读（调试用；没有精读就不会有论文入选） |
| `--no-hf` / `--no-venues` | 不用 Hugging Face 热度 / 不处理会议论文 |
| `--channels telegram` | 临时只推指定渠道（逗号分隔） |
| `--dump candidates.json` | 导出全部候选的分数和精读结论，用来校准提示词 |
| `--only-if-missed` | 当天已成功运行就跳过（定时任务用） |
| `--weekly` | 生成并发送周报（加 `--dry-run` 只预览） |
| `--collect-feedback` | 拉取 TG 回复和 GitHub Issue 反馈 |
| `--refresh-interests` | 立即根据反馈重写兴趣画像的自动区块 |
| `--suggest-keywords` | 根据点赞反馈建议可补充的主题关键词（只建议，不改配置） |
| `--refresh-must-read` | 立即用 LLM 补充一批领域必读，写入 `must_read_auto.toml` |
| `--calibrate` / `--apply-calibration` | 查看不同阈值下的每日篇数和建议分数线 / 立即执行一次自动校准 |
| `--regression` / `--update-baseline` | 跑金标准回归检测评分漂移 / 把当前分数写回基线 |
| `--get-chat-id` | 从 bot 收到的消息里查出 Telegram chat_id |

## 配置

全部配置在 [`config.toml`](config.toml)，启动时会校验：类型或取值错误直接退出，拼错的字段给出最接近的字段名。常用项：

```toml
[settings]
lookback_hours = 96        # 抓取时间窗：容忍 arXiv API 索引延迟 1~3 天（已读记录去重）
min_pick_score = 8.0       # AI Infra 分数线（自动校准会微调）
max_daily_picks = 5        # 安全上限（0 = 不限）
fallback_to_best = true    # 没有论文达标时推当天最高分的 1 篇
push_dedup_days = 30       # 同一篇论文 30 天内不重复推送
run_budget_minutes = 12    # 单次运行时间预算，快用完时跳过剩余精读和会议论文

[ai]                       # AI 前沿板块：独立阈值、名额、画像
enabled = true
min_pick_score = 8.0
max_daily_picks = 3
deep_read_top_n = 8
interests_file = "interests_ai.md"

[llm]                      # 任何 OpenAI 兼容接口
provider = "deepseek"
model = "deepseek-flash"
concurrency = 8            # 摘要打分并发批数
thinking = "disabled"      # DeepSeek 思考模式（可用 tools/compare_thinking.py 对比后再开）

[deep_read]                # 全文精读
top_n = 12                 # 精读摘要分前 12 名，另加阈值 ±0.4 内的边界候选
max_chars = 16000          # 每篇节选长度
blind_authors = true       # 隐去作者和机构
revote_runs = 3            # 精读分离阈值 ≤ 0.3 时共打 3 次取中位数

[venues]                   # 会议新论文（见「工作方式」）
enabled = true
max_score_per_day = 60
deep_read_top_n = 8
max_picks = 3

[delivery]
channels = ["telegram", "smtp"]   # 另支持 pushplus / serverchan / feishu / wecom / dingtalk
```

反馈、周报、配图、阈值校准、领域必读等其余配置项在 `config.toml` 里都有逐项注释。

### 主题

每个主题一段 `[[topics]]`，默认覆盖整个 AI Infra；带 `section = "ai"` 的归入 AI 前沿板块。

```toml
[[topics]]
name = "LLM Serving & Inference"
arxiv_categories = ["cs.DC", "cs.LG", "cs.AI", "cs.PF", "cs.NI", "cs.AR"]
keywords = ["LLM serving", "KV cache", "PagedAttention", "speculative decoding", ...]

[[topics]]
name = "LLM, Agents & Reasoning"
section = "ai"
arxiv_categories = ["cs.CL", "cs.AI", "cs.LG", "cs.MA"]
keywords = ["LLM agent", "tool use", "reasoning", "long context", "evaluation", ...]
```

默认的 AI Infra 主题：LLM Serving & Inference、Training & Distributed Systems、AI Compiler & Kernels、
Agent Runtime & Sandbox、GPU & Accelerator Systems、Storage, Network & Data Infra；
AI 前沿主题：LLM, Agents & Reasoning、ML Models & Methods。

### 领域必读清单

[`must_read.toml`](must_read.toml) 内置 27 条 AI Infra 经典资源，每天按顺序轮播 1 条。追加自己的条目：

```toml
[[items]]
title = "TVM: An Automated End-to-End Optimizing Compiler for Deep Learning (OSDI'18)"
url = "https://arxiv.org/abs/1802.04799"
kind = "paper"          # paper | blog | news | tool
topic = "AI Compiler & Kernels"
reading = "~50 min"
why = "AI 编译器的起点：计算图与 schedule 分离。"
```

清单轮完后（`refresh_mode = "exhausted"`，也可设为 `daily` 或 `off`），LLM 生成一批新候选，逐条校验 URL 可访问性、
按 URL 和标题主题去重后写入 `must_read_auto.toml`。手写的 `must_read.toml` 不会被改动。

## 评分机制

两个板块各有一套兴趣画像和分项细则，分数不可直接比较，各自按自己的阈值选片。

| 板块 | 画像 | 分项（权重） |
|---|---|---|
| 🧱 AI Infra | [`interests.md`](interests.md) | 系统机制 40% · 方向契合 25% · 实验可信 20% · 新意 15% |
| 🧠 AI 前沿 | [`interests_ai.md`](interests_ai.md) | 核心洞察 40% · 重要性 25% · 实验与证据 20% · 新意 15% |

- **分项打分**：精读时模型按 4 个分项分别打分（0-10，有分档锚点，每项附一句引用正文的依据），总分由程序加权计算；
  模型自己的整体印象分保存在 `model_score`，只用于对照。摘要初筛仍由模型直接给一个分；
- **红旗项**：AI Infra 的上层编排 / prompt 工程、只有框架没有机制、与底层系统无关；AI 前沿的 prompt 小技巧、纯刷榜或 demo、
  纯数据集介绍等。命中任意一项总分封顶 5 分，记入 `state/red_flags.json`（含封顶前的分数），周报里列出供核对；
- **基础设施类例外**：IR / 编译器 / 运行时抽象类工作若提出了被广泛采用的机制，实验项按设计论证和采用情况评，不唯实验规模；
- **减少偏差**：精读节选隐去作者、机构和邮箱（`deep_read.blind_authors`）；精读分离阈值不超过 0.3 时，
  再用 0.7 的温度打 2 次分，3 次取中位数（`deep_read.revote_*`）。

分项、权重、锚点、红旗项都定义在 [`arxiv_digest/rubric.py`](arxiv_digest/rubric.py)，提示词里的细则文字也由它生成。

**调优方式**（按效果排序）：

1. 改兴趣画像：把你现在做什么、讨厌什么写进 `interests.md` / `interests_ai.md`，比改代码有效；
2. 改提示词：`arxiv_digest/prompts.py`；
3. 校准分数线：`python daily.py --calibrate` 看建议，或交给自动校准；
4. `--min-score` 临时试跑，不用改配置。

### 阈值自动校准

`[calibration]` 默认开启：每天运行前根据最近 14 天的精读分数分布，找平均篇数最接近 `target_per_day`（默认 3）的阈值，
写回 `config.toml`（工作流提交，TG 收到「⚙️ 阈值自动校准」通知）。为避免每天抖动：

| 参数 | 作用 |
|---|---|
| `min_days = 7` | 至少 7 天历史数据才允许调整 |
| `min_interval_days = 3` | 两次调整至少间隔 3 天 |
| `max_step = 0.3` | 单次最多调 0.3 |
| `tolerance = 0.8` | 当前平均篇数与目标差距不超过 0.8 就不动 |
| `hysteresis = 0.3` | 调整带来的改善必须大于该值 |
| `min_threshold` / `max_threshold` | 阈值安全范围 6.5 ~ 8.8 |

分数是离散的（大量论文正好落在 8.2 这类整档上），若目标落在两档之间，校准会保持不动，所以 `target_per_day` 应选在可达的档位附近。

## 反馈与自我校准

### 在 Telegram 里反馈

TG 上每篇论文是一条独立消息，**直接回复这条消息**即可：

| 回复内容 | 效果 |
|---|---|
| 任意文字，如「机制讲得很清楚」「只有仿真，没意思」 | 模型判断态度（喜欢 / 不喜欢 / 中性）并提取理由，原文保留 |
| `/good`、`/more`、`+ 理由`、👍 | 记为喜欢（命令或 + 后面的文字作为理由） |
| `/bad`、`/less`、`- 理由`、👎 | 记为不喜欢 |
| `/read` | 记为已读 |
| `/good 2610.26501`（不引用消息） | 按论文 id 反馈 |

对消息加 👍 / 👎 表情也会记录，但以文字回复为主。收集后 bot 会逐条回复「记为 👍 / 👎 / 备注」，记错了回复 `/good` 或 `/bad` 更正。
邮件卡片上的「👍 值得读 / 👎 不相关」按钮会生成一个 GitHub Issue，同样被收集。

**什么时候收集**：每次跑日报前先收集一次（Telegram 只保留未拉取的消息 24 小时，日报的触发最稳），
`feedback.yml` 另外每 6 小时收集一次。原始记录在 `state/feedback.json`。

### 反馈怎么生效

1. **参与打分**：最近 30 天的喜欢 / 不喜欢（含理由和原话）注入摘要初筛和全文精读的提示词；
2. **分项校准**：理由按分项归类（「太浅」→ 机制 / 洞察，「仅模拟」「缺 baseline」→ 实验，「不相关」→ 契合，「没新意」→ 新意），
   同一类理由 30 天内出现 2 次以上（`feedback.calibration_min_count`），提示词里就加一条该分项从严或可适当给高的说明；
3. **主题 / 标签权重**：反馈攒够 3 条后，按主题和标签的点赞率做可解释的小幅加减分（单项上限 0.5 / 0.3）；
4. **更新兴趣画像**：新增反馈达到 3 条后，LLM 把偏好总结进 `interests.md` 的 `<!-- AUTO-FEEDBACK -->` 自动区块，手写内容不受影响；
5. **补充关键词**：从点赞论文的标题和标签学候选关键词，写入 `keywords_auto.toml`（每个主题每次最多 2 个），自动合并进检索。

### 其他自动闭环

| 闭环 | 触发 | 做什么 |
|---|---|---|
| **反馈 → 阈值** | 自动校准时（至少 3 条反馈） | 点赞多则阈值略降、差评多则略升（偏置不超过 `feedback_max_bias`） |
| **周报自检** | 每周日 | 统计无达标天数、主题占比、反馈量、运行耗时和全文来源，LLM 给出审计建议，存档 `state/self_check.json` |
| **金标准回归** | 每月 1 号 / 手动 | 固定 29 篇（20 篇历史入选 + 9 篇经典锚点）重跑精读评分，与 `golden_set.json` 基线对比：平均偏差 > 0.6 或单篇 > 1.2，或锚点低于下限 `floor`，就 TG 告警并让 Actions 失败 |

确认提示词或模型的变化是有意的之后，更新回归基线：`python daily.py --regression --update-baseline`。

## 输出

- **Telegram**：1 条目录式概览 + 每篇 1 张卡片。卡片有标题、一句话结论、分项条形，机制 / 实验 / 局限收在可展开引用块里，
  底部是论文页 / PDF / 代码链接；有架构图的论文发带图卡片；
- **邮件**：每篇一张完整卡片（架构图、详细介绍、分项条形和依据、实验数据、局限、标签、反馈按钮），最后是领域必读和统计页脚。
  移动端单列大字号，支持暗色模式；配图以 CID 内嵌；
- **分节**：同一天有多个板块入选时，日报、邮件、TG 都按 🧱 AI Infra / 🧠 AI 前沿 / 📚 会议新论文 分节；
- **日报存档**：`output/YYYY-MM-DD.md`，随工作流提交；
- **周报**：每周日 10:00（北京时间）发送，包括本周方向、最值得读、和上周对比、分项均分、本周红旗、反馈分布、运行耗时和关键词建议。

### 论文库（papers/）

每篇入选论文单独归档成一个页面：

```
papers/
├── index.md          # 索引：主题概览（篇数 / 最近一篇 / 最高分）+ 按月归档（日期 / 分数 / 分项 / 主题 / 一句话）
├── 2611.34615.md     # 单篇页面：评分细则表、问题、详细介绍、机制、实验、局限、启发、元信息
└── osdi26-du.md      # 会议论文同样归档，链接指向论文集页面
```

- 每次推送成功后自动生成并随工作流提交；配图直接引用 arXiv 上的图片地址，不存图片文件和 PDF；
- 页尾有一段结构化卡片（HTML 注释里的 JSON），供程序读取；
- 历史日报可用 `python tools/backfill_papers.py` 回填。

## 部署

### GitHub Actions（推荐）

1. Fork 本仓库，把 `config.toml` 里的邮箱、主题、必读清单改成自己的；
2. 在 `Settings → Secrets and variables → Actions` 添加：

   | Secret | 用途 |
   |---|---|
   | `DEEPSEEK_API_KEY` | 摘要打分和全文精读（不填则用关键词兜底分，不会有论文入选） |
   | `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Telegram 推送 |
   | `SMTP_PASSWORD` | 邮件推送（QQ / 163 邮箱的授权码） |

3. 首次验证：`Actions → arXiv daily digest → Run workflow`（可勾选 `dry_run`）。

内置的工作流（时间均为北京时间）：

| 工作流 | 时间 | 作用 |
|---|---|---|
| `daily.yml` | 08:30 / 10:30 / 12:30 | 日报；`--only-if-missed` 保证当天只成功跑一次，多个时间点是兜底 |
| `retry.yml` | 13:30 | 当天还没成功运行时再补跑一次 |
| `feedback.yml` | 每 6 小时 | 收集 TG 和 Issue 反馈 |
| `weekly.yml` | 周日 10:00 | 周报 |
| `regression.yml` | 每月 1 号 11:00 | 金标准回归 |
| `ci.yml` | 推送和 PR | 代码检查 + 测试 |

所有状态（`state/`、`output/`、`papers/`、自动补充的必读和关键词）由工作流提交回仓库；任何工作流失败都会发 TG 告警。

### 外部定时器（cron-job.org）

GitHub 的 `schedule` 可能被延迟数小时（实测 3~5 小时）。可以用免费的 [cron-job.org](https://cron-job.org/en/)
在 08:30 调 GitHub API 触发 `workflow_dispatch`；当天已跑过会自动跳过，不会重复推送。

准备：

1. 创建 GitHub **fine-grained PAT**（`Settings → Developer settings → Fine-grained tokens`），
   仓库只选本仓库，权限 `Actions: Read and write`，建议 90 天有效期；
2. 注册 [cron-job.org](https://console.cron-job.org/signup)，在 `Settings` 里生成 API Key。

方式 A，一条命令创建：

```bash
python tools/setup-cronjob.py --dry-run --token github_pat_xxx                          # 预览，不联网
CRONJOB_API_KEY=xxx GITHUB_DISPATCH_TOKEN=github_pat_xxx python tools/setup-cronjob.py   # 创建：每天 08:30 Asia/Shanghai
CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --list                                # 查看
CRONJOB_API_KEY=xxx python tools/setup-cronjob.py --delete <jobId>                      # 删除
```

方式 B，在 cron-job.org 网页手动创建：

| 字段 | 值 |
|---|---|
| URL | `https://api.github.com/repos/<owner>/arxiv-digest/actions/workflows/daily.yml/dispatches` |
| Method | `POST` |
| Header | `Authorization: Bearer <PAT>`、`Accept: application/vnd.github+json`、`Content-Type: application/json` |
| Body | `{"ref":"main"}` |
| 时间 | 每天 08:30，时区 `Asia/Shanghai` |
| 通知 | 开启失败邮件通知 |

保存后点 **Test run**，应返回 `HTTP 204`，GitHub Actions 里随后出现一次 `workflow_dispatch` 运行。
PAT 过期后 job 会返回 401（cron-job.org 会发邮件提醒）。

### 本机运行

- **Windows**：任务计划程序每天 08:30 运行 `python C:\path\to\daily.py`，起始位置设为仓库目录；
  `tools/trigger-daily.ps1` 可手动触发云端日报（需要本机 `gh` 已登录）；
- **Linux / VPS**：

  ```cron
  30 0 * * * cd /opt/arxiv-digest && /usr/bin/python3 daily.py >> /var/log/arxiv-digest.log 2>&1
  ```

## 常见问题

**成本多少？**
默认配置下每天约 1000 篇摘要初筛加 30 篇左右全文精读，DeepSeek 约 **¥0.8/天**（以 `[LLM]` 日志行的估算为准，按官方价格和分时段计价）。
会议论文队列积压消化期间每天另外约 ¥0.2~0.3。想省钱可以调小 `lookback_hours`、`max_results_per_topic`、
`deep_read.top_n`、`deep_read.max_chars`，或收窄主题关键词。

**会被 arXiv 限流吗？**
API 请求之间至少间隔 3 秒，全文抓取间隔 1.2 秒，遇到 429 按 `Retry-After` 退避重试；仍失败会回退到 arXiv 分类 RSS（本地做关键词过滤）。
所有主题都抓取失败时发 TG 告警并以非 0 退出。

**同一篇论文的分数为什么会变？**
温度 0 时同一输入的输出基本稳定，变化主要来自：摘要分和全文精读分不同（入选的一定是精读分）；兴趣画像或反馈注入变了；
阈值被自动校准调整；RSS 回退时候选集不同。为减少抖动，阈值附近的论文都会补读全文，精读分接近阈值时再打两次取中位数，
摘要打分按论文 id 固定分批。正常运行时每篇论文只评一次（`state/seen.json` 去重，保留 365 天）。

**为什么没有达标论文也会收到推送？**
保证不断更：没有论文达标时推当天最高分的 1 篇并注明「未达分数线，仅供参考」；当天没有新论文时只发领域必读。
想严格只看达标论文，把 `fallback_to_best` 设为 `false`。

**为什么周日和节假日没有新论文？**
arXiv 周末不公告新论文，这是正常情况：脚本会发一封只有领域必读的日报。如果只是公告或索引延迟，后续时间点（10:30 / 12:30 / 13:30）
会自动重查，论文出现后补发完整日报。抓取窗口默认 96 小时，专门容忍 arXiv 索引比公告晚 1~3 天。

**取不到全文怎么办？**
依次尝试 arXiv HTML、ar5iv 和 PDF 文本抽取；都取不到时该篇当天不入选，下次运行重试。本地运行记得 `pip install pypdfium2`，否则没有 PDF 回退，
会议论文也读不了（日志会提示）。

**LLM 出错会怎样？**
每次调用失败自动重试（默认 3 次，指数退避）；某批摘要打分失败降级为关键词兜底分，这些论文不标记已读，下次重评；
全文精读连续失败 3 次就停止剩余精读。推送全部失败时发 TG 告警并以非 0 退出，不记录已读和当天的运行记录，留给后续时间点补跑。

**邮件里的配图没显示？**
配图是 CID 内嵌的，部分客户端默认折叠图片，点「显示图片」即可。没有配图通常是 arXiv HTML 里没有合适的架构图，或该论文全文来自 PDF。

**邮件进了垃圾箱？**
海外 IP 发国内邮箱有风控概率，建议同时开 Telegram，并把发件人加入白名单。

**GitHub Actions 会自己停吗？**
仓库 60 天无活动会停用 `schedule`；工作流每天回写状态，通常能保持活跃。断更时在 Actions 页面点 Enable 即可。

**论文全文会被上传到别处吗？**
只在你的机器或 Actions runner 上抓取，发给配置的 LLM API（默认 DeepSeek）评分，没有其他中间服务。

## 开发

```bash
pip install ruff==0.17.6
ruff check .                              # 代码检查（规则见 pyproject.toml）
python -m unittest discover -s tests      # 测试，不联网
```

CI 在每次推送和 PR 时跑 ruff，并在 Ubuntu 的 Python 3.11 / 3.12 / 3.13 / 最新版和 Windows 的最新版上跑全部测试。

`tests/test_e2e.py` 是主流程的端到端快照测试：用假的 arXiv、会议论文集、LLM 和推送渠道，把十几种运行场景
（dry-run、正式运行、同日重跑、推送失败、无新论文、全部抓取失败等）完整跑一遍，与 `tests/fixtures/e2e_snapshot.json` 逐项比较；
测试中任何真实网络请求都会直接报错。改了主流程、渲染或状态格式后它会失败，确认变化符合预期后重新生成快照并一起提交：

```bash
ARXIV_DIGEST_UPDATE_SNAPSHOT=1 python -m unittest discover -s tests -p test_e2e.py
```

### 项目结构

```
arxiv-digest/
├── daily.py                     # 命令行入口（Actions 都调用它；也可 python -m arxiv_digest）
├── arxiv_digest/
│   ├── cli.py                   #   参数解析和子命令
│   ├── pipeline.py              #   日报主流程：抓取 → 去重 → 打分 → 精读 → 信号 → 会议论文 → 选片 → 渲染 → 推送 → 记录
│   ├── stages.py                #   主流程的各阶段：打分、精读、会议论文、选片、配图
│   ├── context.py               #   一次运行共享的数据结构
│   ├── config_check.py          #   config.toml 校验
│   ├── core.py                  #   路径、日志、配置、HTTP、日期、分阶段计时
│   ├── store.py                 #   状态文件读写（版本、迁移、原子写入、损坏检测）
│   ├── fetch.py                 #   arXiv API / RSS、Hugging Face Daily
│   ├── venues.py                #   会议官方论文集：列表解析、队列、arXiv 查重
│   ├── llm.py                   #   LLM 调用、重试、JSON 修复、时间预算、用量统计
│   ├── pricing.py               #   DeepSeek 官方价格与分时段计价
│   ├── prompts.py               #   打分和精读提示词
│   ├── rubric.py                #   分项细则、加权总分、红旗项、论文卡片
│   ├── scoring.py               #   摘要批量打分、关键词兜底、排序
│   ├── fulltext.py              #   全文抽取（arXiv HTML / ar5iv / PDF）、配图、精读和缓存
│   ├── signals.py               #   会议录用、Semantic Scholar 信号
│   ├── interests.py             #   兴趣画像、领域必读
│   ├── feedback.py              #   TG / Issue 反馈、理由分类、反馈权重、画像更新
│   ├── calibration.py           #   分数线自动校准
│   ├── archive.py               #   推送记录、每日记录、论文库
│   ├── render/                  #   渲染：common / digest_md / telegram / email_html
│   ├── delivery.py              #   推送渠道
│   ├── weekly.py                #   周报
│   └── regression.py            #   金标准回归
├── config.toml                  # 主题、LLM、精读、会议论文、推送等配置
├── interests.md                 # AI Infra 兴趣画像
├── interests_ai.md              # AI 前沿兴趣画像
├── must_read.toml               # 领域必读（手写）
├── must_read_auto.toml          # 领域必读（LLM 补充，自动维护）
├── keywords_auto.toml           # 反馈补充的关键词（自动维护）
├── golden_set.json              # 金标准回归集
├── tests/                       # 测试（不联网）；公共工具在 tests/helpers.py
├── tools/
│   ├── compare_thinking.py      #   回归集上对比精读开 / 关思考模式
│   ├── backfill_papers.py       #   从历史日报回填论文库
│   ├── backfill_figures.py      #   把归档页配图改为 arXiv 图片地址
│   ├── setup-cronjob.py         #   用 cron-job.org API 创建外部定时任务
│   ├── trigger-daily.ps1        #   手动触发云端日报
│   └── screenshot.mjs           #   按真实移动端视口截图邮件
├── docs/                        # README 里的邮件效果图
├── .github/workflows/           # daily / retry / feedback / weekly / regression / ci
├── .env.example                 # 本地凭据模板（.env 不入库）
├── output/                      # 每日日报 YYYY-MM-DD.md、周报 weekly-*.md
├── papers/                      # 论文库（index.md + 每篇一页）
└── state/                       # 运行状态，由工作流自动提交
    ├── seen.json                #   已读记录
    ├── pushed.json              #   推送记录（30 天内不重复推送）
    ├── digests.json             #   每日入选记录（周报数据源）
    ├── score_history.json       #   每日精读分数分布（阈值校准数据源）
    ├── calibration.json         #   自动校准记录
    ├── feedback.json            #   反馈原始记录
    ├── tg_messages.json         #   TG 消息与论文的对应关系（定位回复）
    ├── deep_cache.json          #   精读缓存
    ├── red_flags.json           #   命中红旗的论文
    ├── venues.json              #   会议论文队列
    ├── self_check.json          #   周报自检历史
    ├── regression.json          #   金标准回归历史
    ├── pricing.json             #   价格表缓存
    ├── s2_cache.json            #   Semantic Scholar 缓存
    └── profile_suggestions.json #   画像更新建议（审计用）
```

## 路线图

- [x] TG 文字回复反馈，理由参与打分校准
- [x] 邮件内反馈（GitHub Issue）
- [x] 主题 / 标签反馈权重学习
- [x] 精读分项细则、红旗项、阈值附近多次打分
- [x] 周报：和上周对比、分项均分、红旗核对
- [x] 会议官方论文集作为新来源
- [x] PDF 抽取换成 pypdfium2
- [ ] 论文库静态站点（GitHub Pages）

## 参与贡献

欢迎 Issue 和 PR，尤其是：

- 评分信号和提示词改进；
- 新的推送渠道（现有 7 个，新增一个只需在 `delivery.CHANNELS` 里注册一个函数）；
- 新的论文来源（会议论文集解析器在 `arxiv_digest/venues.py`）；
- 补充 `must_read.toml` 里的必读资源。

提交前请跑 `ruff check .` 和 `python -m unittest discover -s tests`。

## License

[MIT](LICENSE) © 2026 WANG YIHANG

## 致谢

- [arXiv API](https://info.arxiv.org/help/api/index.html) 与 [arXiv HTML](https://info.arxiv.org/help/html/index.html)、[ar5iv](https://ar5iv.labs.arxiv.org/)
- [Hugging Face Daily Papers](https://huggingface.co/papers)（社区热度信号）
- [USENIX](https://www.usenix.org/)、[MLSys](https://proceedings.mlsys.org/)、[NeurIPS](https://proceedings.neurips.cc/)、[PMLR](https://proceedings.mlr.press/) 的公开论文集
- [DeepSeek](https://www.deepseek.com/)（默认评分模型）
