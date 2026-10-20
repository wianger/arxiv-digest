# arxiv-digest

> 每天从 arXiv 抓取你关心的研究方向，**摘要初筛 + arXiv HTML 全文深读**，只把真正值得读的论文推送到 Telegram 和邮箱。

[![CI](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml)
[![Daily digest](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml)
[![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](#contributing)

![邮件日报效果](docs/preview-email.png)

## 为什么做这个

arXiv 每天在 `cs.AI` / `cs.OS` / `cs.PL` 这些分类里有几百篇新论文，摘要里全是 "we propose a novel framework"。
通用订阅服务（期刊提醒、AI 日报）没法按**你的研究品味**筛选，最后要么被淹没，要么漏掉真正相关的工作。

`arxiv-digest` 的目标很简单：**每天只读 2~5 篇真正值得读的论文**，其余交给规则和 LLM 过滤。
它面向 AI 系统 / AI infra 方向的研究者与工程师，默认配置偏向 **Agent Runtime / Sandbox（OS 级）** 和 **AI Compiler**。

## 特性

| | |
|---|---|
| 🎯 **主题驱动抓取** | arXiv API 布尔检索：分类 AND 摘要关键词 AND 时间窗口，跨天自动去重 |
| 🧪 **两阶段打分** | ①摘要批量初筛 → ②前 N 篇抓 **arXiv HTML 全文**深读再评分，专治标题党 |
| 📋 **可解释的推荐** | 每篇给出「机制要点 / 实验数据 / 局限」，而不是只丢一个链接 |
| ♾️ **阈值制选片** | 达到分数线全部保留（不设数量上限），1 篇首选 + 其余值得读 |
| 📬 **双通道推送** | Telegram 短版即时提醒 + 邮件 HTML 全文归档（支持飞书/企微/钉钉/Server酱等） |
| 🕗 **零服务器** | GitHub Actions 每天 08:30 定时跑，成本 ≈ 0（LLM 约 ¥0.1/天） |
| 🔧 **完全可调** | `interests.md` 兴趣画像、`config.toml` 主题/分数线、评分提示词全开放 |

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
                                         │ 抓 HTML → 节选 → 二次打分 │  无需 PDF 解析
                                         └────────────┬────────────┘
                                         ┌────────────▼────────────┐
                                         │ ⑤ 阈值制选片 + 渲染       │
                                         │ TG 短版 / 邮件 HTML / 归档 │
                                         └─────────────────────────┘
```

**为什么用 arXiv HTML 而不是 PDF 解析？**
arXiv 从 2023 年起为绝大多数论文生成官方 HTML（LaTeXML），保留章节结构、表格和公式的 LaTeX 源码。
直接抓 `arxiv.org/html/<id>` 比 PDF → Markdown（marker / markitdown / MinerU）快一个数量级、零依赖、无需 GPU 模型，
而且没有扫描件/双栏排版问题。取不到 HTML 的论文自动回退到摘要分，不会卡住流水线。

## 快速开始

只需 Python 3.11+（全部用标准库，无第三方依赖）：

```bash
git clone https://github.com/wianger/arxiv-digest.git
cd arxiv-digest

# 1) 先只抓取+打分，不推送（不需要任何 key，会走关键词兜底打分）
python daily.py --dry-run

# 2) 本地真实推送：复制凭据模板
cp .env.example .env
#    填入 TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID / SMTP_PASSWORD（可只填一个渠道）

# 3) 跑一次完整流程
python daily.py
```

常用调试参数：

| 参数 | 作用 |
|---|---|
| `--dry-run` | 只抓取+打分+渲染，不推送、不写状态；会生成 `output/preview-email.html` |
| `--force` | 忽略「已读」记录，重新评估全部候选 |
| `--min-score 6.5` | 临时覆盖分数线（不修改配置） |
| `--no-deep-read` | 跳过全文深读（省时间/费用） |
| `--dump candidates.json` | 导出所有候选的分数与深读结论，用来校准 prompt |
| `--get-chat-id` | 从 bot 消息里自动查出 Telegram chat_id |

## 配置

所有配置集中在 [`config.toml`](config.toml)，感兴趣的关键项：

```toml
[settings]
lookback_hours = 36        # 抓取时间窗（覆盖 arXiv 两次公布 + 容错）
min_pick_score = 7.0       # 分数线：达到的全部保留
max_daily_picks = 0        # 0 = 不限数量
fallback_to_best = true    # 一篇都没达标时，仍推相对最优的 1 篇

[llm]                      # 任何 OpenAI 兼容接口
provider = "deepseek"
model = "deepseek-chat"

[deep_read]                # 全文深读
enabled = true
top_n = 12                 # 深读摘要分前 12 篇
max_chars = 16000          # 每篇节选长度（前 72% 正文 + 尾 28% 结论/局限）

[delivery]
channels = ["telegram", "smtp"]   # 支持 telegram/smtp/feishu/wecom/dingtalk/pushplus/serverchan
```

主题（可多段，按需添加）：

```toml
[[topics]]
name = "Agent Runtime / Sandbox"
arxiv_categories = ["cs.OS", "cs.DC", "cs.CR", "cs.SE", "cs.AI"]
keywords = ["agent sandbox", "microVM", "gVisor", "seccomp", "checkpoint", ...]

[[topics]]
name = "AI Compiler"
arxiv_categories = ["cs.PL", "cs.AR", "cs.DC", "cs.MS", "cs.LG"]
keywords = ["MLIR", "TVM", "Triton", "LLVM", "codegen", "kernel fusion", ...]
```

## 评分与个性化

评分完全由 [`interests.md`](interests.md)（兴趣画像）+ 提示词定义的 4 个维度驱动：

1. **系统机制洞察 40%** — 是否提出了可迁移的底层机制
2. **方向契合 25%** — Agent Runtime / 沙箱 / 执行环境，或 AI Compiler / IR / codegen
3. **实验可信 20%** — 真实系统测量、baseline、ablation
4. **新意 15%** — 相对已有工作的实质增量

明确降分的：上层编排框架、prompt 工程、纯 benchmark 排行、没有真实测量的 "novel framework"。

**调优方式**（按效果排序）：

1. 改 [`interests.md`](interests.md) —— 把你现在做什么、讨厌什么都写进去，比改代码有效；
2. 改 `SYSTEM_PROMPT` / `DEEP_READ_PROMPT`（`daily.py` 里的两段提示词）；
3. 校准分数线：每周看 `--dump` 导出的分布，太冷清就降 0.3~0.5，太多就升；
4. `--min-score` 临时试跑，不用改配置。

## 部署

### GitHub Actions（推荐，已内置）

1. Fork / clone 本仓库，把 `config.toml` 的邮箱/主题改成自己的；
2. 仓库 `Settings → Secrets and variables → Actions` 添加：

| Secret | 用途 |
|---|---|
| `DEEPSEEK_API_KEY` | LLM 摘要打分 + 全文深读（可选，不填走关键词兜底） |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | Telegram 推送 |
| `SMTP_PASSWORD` | 邮件推送（QQ/163 邮箱的 16 位授权码） |

3. 默认 cron `30 0 * * *`（UTC）= 每天北京时间 08:30；
4. 首次验证：`Actions → arXiv daily digest → Run workflow`（可勾 `dry_run` 只验证不发）。

### Windows 本机

任务计划程序 → 每天 08:30 → 程序 `python`，参数 `C:\path\to\daily.py`，起始位置 `C:\path\to\arxiv-digest`。

### VPS / cron

```cron
30 0 * * * cd /opt/arxiv-digest && /usr/bin/python3 daily.py >> /var/log/arxiv-digest.log 2>&1
```

## 常见问题

**成本多少？**
每天约 65 篇摘要初筛（~3 万 token）+ 12 篇全文深读（~8 万 token），DeepSeek 约 **¥0.1~0.3/天**。可以调小 `deep_read.top_n` 或 `max_results_per_topic` 进一步压缩。

**会被 arXiv 限流吗？**
脚本对 arXiv API 做了 3.5s 间隔、HTML 抓取每篇间隔 1.2s，并对 5xx 重试 3 次；请勿把 `top_n` 和并行度调得过激。

**为什么今天只有 2 篇？**
阈值制就是这样：宁少勿滥。想多看可以 `--min-score 6.5` 或改 `min_pick_score`；如果长期 0~1 篇，说明分数线偏高或主题关键词太窄。

**取不到 HTML 全文怎么办？**
自动回退到摘要分并在日报里标注「未取到 HTML 全文」。arXiv 对最新论文的 HTML 生成有延迟，属正常现象。

**邮件进垃圾箱 / 被退信？**
海外 IP 发国内邮箱有风控概率；建议同时开 Telegram 通道，并把发件人加入白名单。

**GitHub Actions 会自己停吗？**
仓库 60 天无活动会自动停用 schedule；本 workflow 每天回写 `state/` 和 `output/`，通常能保持活跃。若发现断更，Actions 页面点 Enable 即可。

**论文全文会不会被上传到别处？**
只在本地/你的 Actions runner 上抓取，发给配置的 LLM API（默认 DeepSeek）做评分，没有第三方中间服务。

## Roadmap

- [ ] 周报：把 7 天日报合并成趋势总结
- [ ] GitHub Pages 自动发布论文时间线
- [ ] 引用数 / 会议接收信号加权
- [ ] 读完反馈闭环（TG 回复 / 👍 调整兴趣画像）

## 项目结构

```
arxiv-digest/
├── daily.py                  # 主流程：抓取 → 打分 → 深读 → 渲染 → 推送 → 状态
├── config.toml               # 主题 / LLM / 深读 / 推送 / 选片
├── interests.md              # 兴趣画像（喂给 LLM）
├── tests/test_core.py        # 纯函数单元测试（不联网）
├── docs/preview-email.png    # 邮件日报效果图
├── .github/workflows/        # daily.yml（定时）+ ci.yml（测试）
├── .env.example              # 本地凭据模板（.env 不入库）
├── state/seen.json           # 已读记录（自动提交）
└── output/YYYY-MM-DD.md      # 每日日报归档
```

## Contributing

欢迎 Issue / PR，尤其是：

- 新的评分信号（引用、会议、作者历史）与提示词改进；
- 新的推送渠道（目前 7 个，新增渠道只需在 `CHANNELS` 里加一个 20 行的函数）；
- 新的论文抓取源（Semantic Scholar、OpenReview 等）。

提交前请跑：`python -m unittest discover -s tests -v`。

## License

[MIT](LICENSE) © 2026 WANG YIHANG

## 致谢

- [arXiv API](https://info.arxiv.org/help/api/index.html) 与 [arXiv HTML](https://info.arxiv.org/help/html/index.html)
- [Hugging Face Daily Papers](https://huggingface.co/papers)（社区热度信号）
- [DeepSeek](https://www.deepseek.com/)（默认评分模型）
