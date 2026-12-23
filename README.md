# arXiv digest

每天从 arXiv 和系统 / AI 会议里挑出值得读的论文，推送到邮箱。每篇都由模型读完全文后打分，并附详细介绍。

[![CI](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml)
[![Daily digest](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<img src="docs/preview-email.png" width="280" alt="手机端邮件">

## 工作方式

1. 按主题抓取 arXiv 新论文，模型根据摘要初筛；
2. 摘要分靠前的读全文，按分项细则打分。取不到全文的不入选；
3. 达到 8.0 分的会议论文和 arXiv 论文放在一起，由模型横向比较 3 轮取平均名次，再和公认的好论文（[标杆](arxiv_digest/anchors.json)）混在一起比，每个方向有自己的标杆和胜率线，不过线的不推，过线的前 6 名重读全文定顺序，AI Infra、AI 前沿各推最多 3 篇，不值得读的不凑数。没推上的进[备选清单](papers/backlog.md)，每天和新论文重新比较，不按天数过期（连续 10 天排在后半区才退出），周报列出其中最好的 10 篇；
4. 推送到邮箱，附 1 条领域必读，并归档到 [`papers/`](papers/index.md)。每周日另发周报。

会议论文来自 OSDI、NSDI、FAST、ATC、SOSP、EuroSys、ASPLOS、SIGCOMM、SIGMOD、VLDB、ISCA、MICRO、HPCA、MLSys、NeurIPS、ICLR、ICML。

## 快速开始

需要 Python 3.12+ 和 [DeepSeek](https://platform.deepseek.com/) 的 API key。

```bash
git clone https://github.com/wianger/arxiv-digest.git
cd arxiv-digest
pip install pypdfium2 pillow   # 可选：读 PDF、压缩配图（版本见 .github/workflows/daily.yml）
cp .env.example .env           # 填写密钥
python daily.py --dry-run      # 只预览，不推送
python daily.py                # 正式运行
```

其他参数见 `python daily.py --help`。

## 配置

| 文件 | 内容 |
|---|---|
| [`config.toml`](config.toml) | 主题、分数线、每天篇数、会议来源、邮件服务器，每项都有注释 |
| [`interests_ai_infra.md`](interests_ai_infra.md)、[`interests_ai.md`](interests_ai.md) | 你的研究兴趣，最影响选出什么论文 |
| [`must_read.toml`](must_read.toml) | 领域必读清单 |
| [`arxiv_digest/rubric.py`](arxiv_digest/rubric.py) | 评分细则和权重 |

### 专题

想临时盯住某个细分方向（比如 AI Infra 里的 KV cache）时，在 `config.toml` 末尾加一段 `[[focus]]`（现在跟踪的两个专题就在那里，不需要时删掉那一段或把 until 改早）：

```toml
[[focus]]
name = "KV Cache"
section = "infra"                          # infra / ai：用哪个分区的评分细则和兴趣画像
until = "2027-01-31"                       # 过了这天自动停止
keywords = ["KV cache", "prefix caching"]
interests = """这个细分方向关注什么，几句话"""
arxiv_categories = ["cs.SE"]                # 可选：同分区主题的分类之外再加几个
min_score = 7.5                             # 可选：全文达标线，默认 8.0
ignore_flags = ["dataset_only"]             # 可选：不适用的红旗项（不封顶）
```

每天北京时间 12:45（[`focus.yml`](.github/workflows/focus.yml)，即 `python daily.py --focus`）按专题关键词抓同分区的 arXiv 分类和会议论文，用「兴趣画像 + 专题说明」打分，摘要分够到达标线以下 0.5 分的都读全文（每次最多 30 篇；日报已经精读过的不重读，沿用日报的机制、实验、新意分和评语，只让模型判断是否属于专题、重评方向契合，不属于的封顶 5 分，也不占名额），全文分达标的（默认 8.0，Coding Benchmark 是 7.5）横向比较、过标杆线后取最多 3 篇（Coding Benchmark 用自己的 8 篇公认基准论文当标杆），单独发一封「arXiv 专题」邮件，没推上的进备选池、每天重新比较；推送前逐篇确认切题，沾边的不推。第一次运行往回看 30 天；没评完（超出精读名额、时间不够）的下次从中断处接着抓；同一天接着评出来的新论文不再发信，顺延到第二天，每个专题一天最多一封。被 arXiv 限流没抓到时，等其他专题跑完再试一次，还不行就发提醒，13:15 的兜底运行会再补。专题和日报互不影响（专题只读日报的精读缓存）：已读记录分开（同一篇论文两边都可能收到），不进周报和 `papers/`，状态在 `state/focus.json` 和 `state/focus_deep_cache.json`（日报不碰这两个文件，所以两边可以同时运行）。

## 部署到 GitHub Actions

1. Fork 本仓库，把 `config.toml` 里的主题改成自己的；
2. 在 `Settings → Secrets and variables → Actions` 添加 `DEEPSEEK_API_KEY`、`SMTP_USER`（QQ 邮箱地址）、`SMTP_PASSWORD`；
3. 在 `Actions → arXiv daily digest → Run workflow` 勾选 `dry_run` 试跑一次。

之后每天北京时间 12:10 自动运行（避开 arXiv 冬令时 09:00 才公布；DeepSeek 工作日北京 09:00-12:00、14:00-18:00 是高峰价），失败会在当天自动重试，并发邮件告警。只抓到一部分时先发已有的，当天晚些时候再补发一封。

<details>
<summary>GitHub 定时不准时怎么办</summary>

GitHub 的定时任务可能晚几个小时。可以在 [cron-job.org](https://cron-job.org/) 建每天 12:10 和 13:30（Asia/Shanghai）的两个任务来触发（第二个用来补跑），当天已经跑过会自动跳过：

- URL：`https://api.github.com/repos/<用户名>/arxiv-digest/actions/workflows/daily.yml/dispatches`
- 方法：`POST`，内容：`{"ref":"main"}`
- 请求头：`Authorization: Bearer <token>`、`Accept: application/vnd.github+json`

token 用 GitHub 的 fine-grained token，只选本仓库，权限为 `Actions: Read and write`。

</details>

## 开发

```bash
pip install ruff               # 版本见 .github/workflows/ci.yml
ruff check .
python -m unittest discover -s tests
```

改了推送内容或状态格式后，端到端快照测试会失败。确认变化符合预期后重新生成：

```bash
ARXIV_DIGEST_UPDATE_SNAPSHOT=1 python -m unittest discover -s tests -p test_e2e.py
```

## License

[MIT](LICENSE)
