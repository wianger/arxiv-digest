# arXiv digest

每天从 arXiv 和系统 / AI 会议里挑出值得读的论文，推送到邮箱。每篇都由模型读完全文后打分，并附详细介绍。

[![CI](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/ci.yml)
[![Daily digest](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml/badge.svg)](https://github.com/wianger/arxiv-digest/actions/workflows/daily.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

<img src="docs/preview-email.png" width="280" alt="手机端邮件">

## 工作方式

1. 按主题抓取 arXiv 新论文，模型根据摘要初筛；
2. 摘要分靠前的读全文，按分项细则打分。取不到全文的不入选；
3. 会议论文和 arXiv 论文一起排名，AI Infra、AI 前沿各推最多 3 篇达到 8.0 分的，超出的顺延，最多 4 天；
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
