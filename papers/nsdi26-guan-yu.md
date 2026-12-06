# EROICA: Online Performance Troubleshooting for Large-scale Model Training

> **日期**：2026-12-06 · **分数**：8.65/10（全文深读） · **主题**：Training & Distributed Systems · **发表**：NSDI 2026

[NSDI](https://www.usenix.org/conference/nsdi26/presentation/guan-yu) · [PDF](https://www.usenix.org/system/files/nsdi26-guan-yu.pdf)

## 一句话结论

值得读：真实十万GPU生产验证、机制清晰可迁移，是训练集群排障的强系统论文

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 8.5 | 用(β,μ,σ)三元组摘要函数运行时行为，差分可观测性定位根因，机制具体可迁移 |
| 方向契合 | 25% | 9 | 大规模GPU集群训练性能诊断，正中分布式训练/集群运维核心方向 |
| 实验可信 | 20% | 9 | 10万GPU生产部署1.5年，80个真实问题78个定位成功，多案例含迭代时间数字 |
| 新意 | 15% | 8 | 行为模式摘要+差分定位替代原始profiling分析，思路新颖但基于已有profiler |

## 要解决的问题

大规模GPU集群训练性能问题难以在线定位根因，监控太粗、profiling太重无法全集群覆盖

## 详细介绍

EROICA面向十万GPU生产集群的LMT在线性能排障系统。核心是把每个函数在关键路径上的运行时行为摘要为(β,μ,σ)三元组（关键路径占比、资源利用率均值/标准差），数据量从3GB降到30KB，再用距期望距离与差分距离定位异常函数，无需时钟同步。生产部署1.5年，80个难题定位78个（97.5%），吞吐提升20%-100%，3400GPU定位仅3分钟。

## 机制要点

- 函数行为摘要为(β,μ,σ)，数据量降10^5倍且免时钟同步
- 关键路径定义按GPU kernel>mem>comm>Python优先级
- 差分可观测性用中位数+MAD鲁棒定位异常worker

## 实验 / 数据

3072/3400/2560 GPU真实案例，迭代时间5s→3.6s、10.5s→8.5s；定位3分钟，profiling开销约20s

## 局限

依赖函数行为跨worker一致的假设；无法诊断训练任务外的进程（附录B失败案例）

## 对读者的启发

用统计摘要替代原始trace做跨节点差分比较，是低成本全集群可观测性的可迁移范式

## 元信息

- **作者**：Yu Guan, Zhiyu Yin, Haoyu Chen, Sheng Cheng, Chaojie Yang, Kun Qian, Tianyin Xu, Pengcheng Zhang, Yang Zhang, Hanyu Zhao, Yong Li, Dennis Cai, Ennan Zhai
- **标签**：`training` `troubleshooting` `profiling`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"id": "nsdi26-guan-yu", "title": "EROICA: Online Performance Troubleshooting for Large-scale Model Training", "url": "https://www.usenix.org/conference/nsdi26/presentation/guan-yu", "pdf": "https://www.usenix.org/system/files/nsdi26-guan-yu.pdf", "code": "", "venue": "NSDI 2026", "section": "infra", "topic": "Training & Distributed Systems", "tags": ["training", "troubleshooting", "profiling"], "score": 8.65, "score_source": "deep", "model_score": 8.6, "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 8.5, "reason": "用(β,μ,σ)三元组摘要函数运行时行为，差分可观测性定位根因，机制具体可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "大规模GPU集群训练性能诊断，正中分布式训练/集群运维核心方向"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "10万GPU生产部署1.5年，80个真实问题78个定位成功，多案例含迭代时间数字"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "行为模式摘要+差分定位替代原始profiling分析，思路新颖但基于已有profiler"}], "red_flags": [], "verdict": "值得读：真实十万GPU生产验证、机制清晰可迁移，是训练集群排障的强系统论文", "problem": "大规模GPU集群训练性能问题难以在线定位根因，监控太粗、profiling太重无法全集群覆盖", "summary": "EROICA面向十万GPU生产集群的LMT在线性能排障系统。核心是把每个函数在关键路径上的运行时行为摘要为(β,μ,σ)三元组（关键路径占比、资源利用率均值/标准差），数据量从3GB降到30KB，再用距期望距离与差分距离定位异常函数，无需时钟同步。生产部署1.5年，80个难题定位78个（97.5%），吞吐提升20%-100%，3400GPU定位仅3分钟。", "method": ["函数行为摘要为(β,μ,σ)，数据量降10^5倍且免时钟同步", "关键路径定义按GPU kernel>mem>comm>Python优先级", "差分可观测性用中位数+MAD鲁棒定位异常worker"], "results": "3072/3400/2560 GPU真实案例，迭代时间5s→3.6s、10.5s→8.5s；定位3分钟，profiling开销约20s", "limitations": "依赖函数行为跨worker一致的假设；无法诊断训练任务外的进程（附录B失败案例）", "takeaway": "用统计摘要替代原始trace做跨节点差分比较，是低成本全集群可观测性的可迁移范式", "date": "2026-12-06"} -->
