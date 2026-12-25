# FlashAttention-4: Algorithm and Kernel Pipelining Co-Design for Asymmetric Hardware Scaling

> **日期**：2026-12-25 · **分数**：8.65/10（全文深读） · **主题**：AI Compiler & Kernels · **发表**：MLSys 2026

![架构图](https://arxiv.org/html/2603.05451v1/Figures/FA4_FWD_p3.png)

[MLSys](https://mlsys.org/2026/papers/0c877a5e-b3eb-51cf-8893-ed41748ecc9d) · [PDF](https://arxiv.org/pdf/2603.05451)

## 一句话结论

值得精读：机制具体、真实B200测量充分，是硬件感知kernel协同设计的范本

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 9 | 针对Blackwell非对称扩展，提出FMA多项式模拟exp、条件softmax重缩放、2-CTA MMA+DSMEM重排dQ减半原子加等具体可迁移机制 |
| 方向契合 | 25% | 9 | 正中读者核心方向：GPU体系结构感知的attention kernel与编译栈（CuTe-DSL），含TMEM/2-CTA等硬件机制 |
| 实验可信 | 20% | 8 | B200真实测量，对比cuDNN 9.13/Triton，1613 TFLOPs(71%)，有确定性bwd消融；但缺逐技术消融与精度端到端验证 |
| 新意 | 15% | 8 | 相对FA-3/Hopper有实质增量：exp模拟、条件重缩放、2-CTA dQ分解均为新机制，但部分为已有思路的硬件适配 |

## 要解决的问题

Blackwell上tensor core吞吐翻倍而SMEM带宽与MUFU指数单元不变，attention瓶颈从MMA转向非矩阵单元

## 详细介绍

论文针对Blackwell非对称硬件扩展，重设计attention前反向流水线：用FMA多项式模拟exp并与MUFU分担、条件跳过softmax重缩放、利用TMEM与2-CTA MMA经DSMEM重排dQ以减半SMEM流量和全局原子加，并加入LPT调度与确定性反向。B200上BF16达1613 TFLOPs（71%峰值），较cuDNN 9.13快1.3×、Triton快2.7×，CuTe-DSL实现编译快20-30×。

## 机制要点

- FMA多项式模拟2^x并与MUFU分担10-25%指数计算，缓解MUFU瓶颈
- 条件softmax重缩放（阈值τ=log2(256)）跳过冗余向量乘
- 2-CTA MMA+DSMEM重排dQ，SMEM流量降约30%且原子加减半
- LPT调度在causal/varlen下提升4-14% FLOPS

## 实验 / 数据

B200 BF16，seqlen 1k-32k，head dim 64/128/(192,128)；1613 TFLOPs(71%)，1.3× cuDNN 9.13、2.7× Triton；确定性bwd达非确定性75%速度；编译2.5s vs 55s

## 局限

仅B200/B100单卡测量，缺逐技术消融与端到端训练精度验证；cuDNN新版已吸收部分技术使对比收窄

## 对读者的启发

当MMA吞吐远超非矩阵单元时，应把exp/重缩放等非矩阵操作显式分摊到FMA/整数ALU并重排流水线

## 元信息

- **作者**：Ted Zadouri, Markus Hoehnerbach, Jay Shah, Vijay Thakkar, Tri Dao
- **标签**：`flash-attention` `blackwell` `kernel` `pipelining`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"url": "https://mlsys.org/2026/papers/0c877a5e-b3eb-51cf-8893-ed41748ecc9d", "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 9.0, "reason": "针对Blackwell非对称扩展，提出FMA多项式模拟exp、条件softmax重缩放、2-CTA MMA+DSMEM重排dQ减半原子加等具体可迁移机制"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "正中读者核心方向：GPU体系结构感知的attention kernel与编译栈（CuTe-DSL），含TMEM/2-CTA等硬件机制"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 8.0, "reason": "B200真实测量，对比cuDNN 9.13/Triton，1613 TFLOPs(71%)，有确定性bwd消融；但缺逐技术消融与精度端到端验证"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "相对FA-3/Hopper有实质增量：exp模拟、条件重缩放、2-CTA dQ分解均为新机制，但部分为已有思路的硬件适配"}], "red_flags": [], "problem": "Blackwell上tensor core吞吐翻倍而SMEM带宽与MUFU指数单元不变，attention瓶颈从MMA转向非矩阵单元", "takeaway": "当MMA吞吐远超非矩阵单元时，应把exp/重缩放等非矩阵操作显式分摊到FMA/整数ALU并重排流水线", "date": "2026-12-25"} -->
