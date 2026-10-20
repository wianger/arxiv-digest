# arXiv 每日精选（Agent Infra / AI Compiler / 任意主题）

每天早上自动从 arXiv 抓取指定主题的新论文 → 去重 → 用 LLM 打分 → **达到分数线的全部保留（不设数量上限），最值得读的那篇放在最前面** → 邮件发完整日报 + Telegram 收短版即时提醒。

只用 Python 标准库，零第三方依赖；跑在 GitHub Actions 上完全免费，不需要服务器。

```
                 ┌──────────────┐        ┌──────────────┐
  config.toml →  │ ① 抓取        │  按主题   │ ② 去重 + 热度 │
 topics/关键词    │ arXiv API     │ ──────→  │ seen.json    │
                 │ 分类 AND 关键词│        │ HF upvotes   │
                 └──────────────┘        └──────┬───────┘
                                                │ 候选池（30~200 篇）
                                       ┌────────▼────────┐
                                       │ ③ LLM 打分       │  兴趣画像 interests.md
                                       │ 相关性/影响/新颖/可信│  一次批量评分
                                       └────────┬────────┘
                             ┌──────────────────▼──────────────────┐
                             │ ④ 阈值制选片：≥ min_pick_score 全留  │
                             │ 1 篇首选 + 其余值得读 + 主题多样性    │
                             └──────────────────┬──────────────────┘
                     ┌──────────────────────────▼──────────────────────────┐
                     │ ⑤ 渲染中文日报 → 邮件(HTML 全文) + TG(短版提醒)      │
                     │   同时归档 output/日期.md，state 记录已读             │
                     └─────────────────────────────────────────────────────┘
```

## 方案选型：为什么不直接用现成服务？

| 方式 | 成本 | 优点 | 缺点 |
|---|---|---|---|
| 订阅现成服务（Scholar Inbox、Hugging Face Daily Papers、各类 AI 日报） | 免费~$$ | 零开发 | 主题/推送时间/筛选标准都无法定制，不能"按我的标准把好的都留下" |
| **本仓库（GitHub Actions + arXiv API + LLM 打分）** | ≈ ¥0 | 完全可控、可解释、可迭代；无服务器 | 需要 30 分钟配置 |
| 自建服务器 + cron + 数据库 | 服务器钱 | 最灵活 | 运维成本高，对"每天 1 封日报"是杀鸡用牛刀 |
| DSH 会话内定时提醒（`schedule_create`） | 免费 | 零代码，还能在对话里追问论文 | 需要 DSH 应用在线；适合调参/评审阶段，不适合长期无人值守 |

**结论：长跑用 GitHub Actions 跑这个脚本；调参阶段用 DSH 定时提醒辅助。**

## 5 分钟本地试跑（不推送）

```bash
cd arxiv-digest
python daily.py --dry-run                    # 按 config 里的分数线
python daily.py --dry-run --min-score 6.0    # 临时放宽，多看几篇
```

dry-run 会真实抓取 arXiv、用关键词启发式打分（未配 LLM key 时），把今天的候选打出来给你看。确认选题和关键词靠谱后再接 LLM key 和推送渠道。

想在本机直接真实收推送：复制 `.env.example` 为 `.env`，填好 `TELEGRAM_BOT_TOKEN`、`TELEGRAM_CHAT_ID`、`SMTP_PASSWORD`，然后 `python daily.py`（不加 `--dry-run`）。`.env` 已在 `.gitignore` 里，不会被提交。

**注意**：关键词兜底分的尺度和 LLM 分不一样，偏保守。只跑兜底分时建议 `min_pick_score = 6.0`；接上 LLM 后再用 7.0。

## 上线：30 分钟

### 1. 建仓库
新建一个 GitHub 仓库（private 也可以），把本目录内容放到**仓库根目录**（`.github/`、`daily.py`、`config.toml`、`interests.md` 都在根目录）。

### 2. 配推送渠道（已选好：Telegram 短版 + 邮件全文）

[config.toml](config.toml) 默认 `channels = ["telegram", "smtp"]`，两个渠道发的内容不一样：

- **Telegram** → 短版：今日首选标题 + 一句话 + 其余篇名列表 + 统计，手机上一眼看完（避开 TG 单条 4096 字符上限）；
- **邮件** → 完整版：作者 / PDF / 代码 / 社区热度 / 标签，适合细读和长期检索。

**① Telegram（@wiang_arxiv_bot）**

1. 填 `TELEGRAM_BOT_TOKEN`（本地 `.env` 已填好；GitHub Actions 用仓库 Secrets）；
2. 在 Telegram 里给 [@wiang_arxiv_bot](https://t.me/wiang_arxiv_bot) 发一条消息（点「开始 / Start」）；
3. 运行 `python daily.py --get-chat-id`，把输出里的 `TELEGRAM_CHAT_ID=...` 写进 `.env`（GitHub Actions 加到 Secrets）。

**② 邮件（QQ 邮箱，完整 HTML 日报）**

1. 登录 QQ 邮箱网页版 → 设置 → 账号与安全 → 找到「POP3/IMAP/SMTP/Exchange/CardDAV 服务」→ 开启 SMTP；
2. 按提示用手机发短信验证，拿到 **16 位授权码**（不是 QQ 密码）；
3. 改 `[delivery.smtp]` 里的 `username` / `from` / `to` 为你的 QQ 邮箱，`password` 保持 `${SMTP_PASSWORD}`；
4. 填凭据：**GitHub Actions** → 仓库 Secrets 加 `SMTP_PASSWORD` = 授权码；**本地跑** → `.env` 里写 `SMTP_PASSWORD=授权码`。

> 官方步骤：[QQ 邮箱帮助 · 如何开启 SMTP 并获取授权码](https://help.mail.qq.com/detail/0/1087)

> 想加回微信推送（PushPlus）、飞书、企业微信、钉钉、Server 酱：代码里都实现了，往 `channels` 里加名字再填对应凭据即可。

### 3. 配大模型（可选但强烈建议）
在 `config.toml` 的 `[llm]` 里保持 `provider = "deepseek"`，然后到 GitHub 仓库 `Settings → Secrets and variables → Actions` 添加：

| Secret | 说明 |
|---|---|
| `DEEPSEEK_API_KEY` | DeepSeek 开放平台 key（或任何 OpenAI 兼容接口的 key） |

不想用 LLM：把 `provider` 改成 `"none"`，走关键词兜底打分。**建议先跑一周兜底分，看看候选质量，再决定要不要上 LLM。**

### 4. 加主题
`config.toml` 的 `[[topics]]` 直接复制一段改就行：

```toml
[[topics]]
name = "Agent Infra"
arxiv_categories = ["cs.AI", "cs.LG", "cs.SE", "cs.DC"]
keywords = ["agent harness", "agent infrastructure", "tool use", "KV cache", ...]
```

规则：
- `arxiv_categories` 定大类（**必须至少有一个**），`keywords` 在**摘要**里做布尔匹配，多词短语用引号。
- 关键词 8~15 个最合适：太宽噪音多，太窄会漏。宽词（`compiler`、`agent`）+ 窄词（`MLIR`、`computer-use agent`）搭配。
- 想收全某分类的所有新论文：把 `keywords` 留空，靠 LLM 打分去筛（成本更高）。

### 5. 手动触发验证
仓库 `Actions → arXiv daily digest → Run workflow`。第一次跑完应该收到 TG 短版 + 邮件全文，并在仓库里看到 `state/seen.json` 和 `output/2026-10-20.md`。

> 调试技巧：手动触发时可以勾选 `force`（忽略已读、强制重新评估）、`dry_run`（只跑不打推送，用来验证云端配置）和填 `min_score`（临时改分数线）。注意 `force` 会给当天再推一次。

之后每天北京时间 08:30 自动跑（想改时间就改 `.github/workflows/daily.yml` 里的 cron，注意是 **UTC**）。

## 选片策略：好的都要，不设上限

`config.toml` 里三个参数控制：

```toml
min_pick_score = 7.0      # 分数线：LLM 打分 ≥ 这个值的全部保留（跑一周按每天保留篇数微调）
max_daily_picks = 0       # 最多保留几篇；0 = 不限
fallback_to_best = true   # 一篇都没达标时，仍推"相对最优"的 1 篇
```

- 邮件里第 1 篇是"今日首选"（完整卡片），其余是"其余值得读"（紧凑卡片）；TG 只发短版；
- 想多看就调低 `min_pick_score`，想精读就调高；某天临时想看宽松一点，跑 `--min-score 6.0`；
- 主题多样性：如果今天首选和昨天首选是同一个主题，且差距不大，会自动换一篇，避免连续几天全是 Agent 或全是 Compiler。

## 其他调度方式

**Windows 本机（不想用 GitHub）**：任务计划程序 → 创建基本任务 → 每天 08:30 → 启动程序：

```
程序：python
参数：C:\path\to\arxiv-digest\daily.py
起始于：C:\path\to\arxiv-digest
```

缺点是电脑必须开机联网。**VPS**：`crontab -e` 加 `30 0 * * * cd /path/arxiv-digest && /usr/bin/python3 daily.py`。

## 调优（真正决定"值不值得读"准不准的部分）

1. **`interests.md` 是核心**：把你现在做什么、关心什么、讨厌什么都写进去，它会被拼进 LLM 提示词。每周花 2 分钟更新一次，比改代码有用。
2. **打分权重**：`daily.py` 里的 `SYSTEM_PROMPT` 定义了相关性/影响/新颖/可信度 4 个维度和加减分规则，直接改它。
3. **反馈闭环**：哪篇推荐得好/不好，把原因写进 `interests.md` 的"减分项"（例如"纯 benchmark 刷榜的不要"）。有人用这种方式两三周就能把命中率调上来。
4. **别迷信单一来源**：脚本已接入 Hugging Face Daily Papers 的 upvotes 作为社区热度加权（`hf_boost`）。想要更全的"影响力"信号，可以再加 Semantic Scholar / 引用数 / 作者历史，但先跑起来再说。
5. **分数线校准**：连着跑一周，看每天实际保留几篇——如果每天 15+ 篇说明分数线太低（信息过载），如果经常 0~1 篇说明太高（可能漏掉好论文）。LLM 模式下 7.0 起步，按这个节奏微调。

## 已知坑

- **arXiv API 频率**：官方要求约 3 秒 1 次请求，脚本已在每个主题间 `sleep 3.5`；不要为了赶时间把多主题并发。
- **"新论文"的时间窗**：arXiv 每天 00:00 UTC 前后公布一批。默认 `lookback_hours = 36` 覆盖两批 + 容错，靠 `state/seen.json` 去重，不会重复推送。
- **GitHub Actions 的 cron 是 UTC**，且可能延迟 5~30 分钟，不是准点闹钟。
- **60 天仓库无活动会自动停用 scheduled workflow**：本 workflow 每天提交 `output/` 归档，通常能保持活跃；如果哪天发现不推了，去 Actions 页面点一下 Enable，或改用 VPS。
- **邮件可能进垃圾箱**：海外 IP 发 QQ/163 邮箱有风控概率，所以默认同时推到 TG；第一次跑完去垃圾箱里找一下，把发件人加白名单。
- **Telegram 需要代理（接收端）**：GitHub Actions 在海外，发送不受影响；但手机上要能连上 TG 才看得到。推不到时先在手机里点开 bot 会话确认。PushPlus（微信）必须实名，不实名调用发送接口会失败。
- **TG 单条 4096 字符上限**：所以 TG 只发短版，完整内容在邮件里；短版列表超过 12 篇会折叠成"另有 N 篇"。
- **arXiv API 偶发 5xx**：脚本重试 3 次后跳过该主题，不会整条流水线挂掉。
- **LLM 返回非 JSON**：有兜底（自动降级为关键词分），不会漏推；但看到 `（兜底分）` 前缀时说明提示词要调。
- **摘要会夸大**：日报给的是"为什么值得读"而不是结论转述，最终请点链接看原文。

## 成本

- GitHub Actions：公开仓库免费；私有仓库每月 2000 分钟免费额度，每天一次跑 1~2 分钟，绰绰有余。
- LLM：每天 100 篇摘要 ≈ 3~4 万 token，deepseek-chat 约 **¥0.02~0.1/天**。可以用 `batch_size` / `max_results_per_topic` 控制。
- 推送渠道：TG Bot API 免费、无额度限制；QQ 邮件免费。想加微信推送（PushPlus）也够用（实名用户每天 200 次）。

## 目录

```
arxiv-digest/
├── daily.py                  # 主流程（抓取/去重/打分/渲染/推送/状态）
├── config.toml               # 主题、LLM、推送渠道、选片分数线
├── interests.md              # 兴趣画像（喂给 LLM，调优入口）
├── .env.example              # 本地跑时复制成 .env 填凭据（.env 不入库）
├── .github/workflows/daily.yml
├── state/seen.json           # 已读记录（自动生成，随仓库提交）
└── output/YYYY-MM-DD.md      # 每日日报归档
```

## 进阶玩法

- 日报归档 + GitHub Pages：`output/` 直接当静态站点，形成自己的论文时间线。
- 多源合并：arXiv + HF Daily + Semantic Scholar 趋势，用同一个 LLM 打分器统一排序。
- 推送后追问：把当天论文标题存成索引，配合 DSH 会话直接问"这篇和 XX 比怎么样"。
- 周报：每周日把 7 天的 `output/*.md` 合并，让 LLM 写一段"本周该方向的 3 个趋势"。
- 播客化：用 TTS 把日报转成 3 分钟音频，通勤路上听。
