# Prism: Cost-Efficient Multi-LLM Serving via GPU Memory Ballooning

> **日期**：2026-12-24 · **分数**：8.85/10（全文深读） · **主题**：LLM Serving & Inference · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/yu-shan) · [PDF](https://www.usenix.org/system/files/osdi26-yu-shan.pdf)

## 一句话结论

值得精读：机制具体可复现、有真实集群与生产数据，是显存弹性共享的强参考

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 9 | kvcached 用 CUDA VMM 做虚拟/物理页解耦，2MB 页按需映射，统一权重与 KV 池并支持跨模型回收 |
| 方向契合 | 25% | 9 | 正中 LLM serving 核心：多模型共置、KV cache 管理、SLO 调度与 GPU 显存共享 |
| 实验可信 | 20% | 9 | 32×H100 真实集群、58 模型、两条生产 trace，对比 MuxServe++/QLM/ServerlessLLM，含消融与生产部署 |
| 新意 | 15% | 8 | 把虚拟化 ballooning 引入 GPU 显存统一空间/时间共享，KVPR 放置与 slack 仲裁为实质增量 |

## 要解决的问题

多 LLM 共置服务中，静态空间共享碎片化、纯时间共享换入换出抖动，无法同时满足 SLO 与利用率

## 详细介绍

Prism 基于生产 trace 发现模型呈动态 bursty-group 与请求级剧烈波动，提出以 GPU 显存为中心的统一共享框架。核心是 kvcached balloon driver：用 CUDA VMM 解耦虚拟/物理显存，2MB 页按需映射，统一管理权重与 KV 池，配合引擎池与并行权重加载实现秒级激活；控制面用 KVPR 负载感知放置与 Moore-Hodgson slack 仲裁。32×H100 上 TTFT SLO 达成率最高 3.3×，同 SLO 下成本降 2×以上，已开源并在 10K+ GPU 生产部署。

## 机制要点

- kvcached 用 CUDA VMM 实现 2MB 粒度跨模型显存回收，零改动 attention kernel
- eTensor 抽象保持与 PagedAttention/CUDA graph 兼容，仅 22 行接入 SGLang
- KVPR 放置 + Moore-Hodgson slack 仲裁两级调度，统一空间与时间共享

## 实验 / 数据

32×H100、58 模型、Hyperbolic/Arena-Chat trace；99% TTFT 达成率下 16 GPU vs MuxServe++ 32 GPU；激活 1B-8B<0.7s、70B 1.5s；弹性开销 TTFT 3-5%

## 局限

TTFT 优先、TPOT 为副作用；依赖 CUDA VMM 与 NVLink；eviction 阈值 45s 等超参需按 trace 调

## 对读者的启发

把显存管理下沉到 GPU runtime 层、以虚拟地址空间+按需物理页统一权重与 KV 池，是跨模型弹性共享的可迁移范式

## 元信息

- **作者**：Shan Yu, Yifan Qiao, Mingyuan Ma, Yangmin Li, Shuo Yang, Xinyuan Tong, Yang Wang, Zhiqiang Xie, Yuwei An, Shiyi Cao, Ke Bao, Deepak Vij, Xiaoning Ding, Yichen Wang, Qingda Lu, Zhong Wang, Gao Gao, Harry Xu, Junyi Shu, Jiarong Xing, Ying Sheng
- **标签**：`kv-cache` `memory-ballooning` `multi-model-serving` `production`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"url": "https://www.usenix.org/conference/osdi26/presentation/yu-shan", "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 9.0, "reason": "kvcached 用 CUDA VMM 做虚拟/物理页解耦，2MB 页按需映射，统一权重与 KV 池并支持跨模型回收"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "正中 LLM serving 核心：多模型共置、KV cache 管理、SLO 调度与 GPU 显存共享"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "32×H100 真实集群、58 模型、两条生产 trace，对比 MuxServe++/QLM/ServerlessLLM，含消融与生产部署"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "把虚拟化 ballooning 引入 GPU 显存统一空间/时间共享，KVPR 放置与 slack 仲裁为实质增量"}], "red_flags": [], "problem": "多 LLM 共置服务中，静态空间共享碎片化、纯时间共享换入换出抖动，无法同时满足 SLO 与利用率", "takeaway": "把显存管理下沉到 GPU runtime 层、以虚拟地址空间+按需物理页统一权重与 KV 池，是跨模型弹性共享的可迁移范式", "date": "2026-12-24"} -->
