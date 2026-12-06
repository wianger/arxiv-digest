# MPK: A Compiler and Runtime for Mega-Kernelizing Tensor Programs

> **日期**：2026-12-06 · **分数**：9.1/10（全文深读） · **主题**：AI Compiler & Kernels · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/cheng) · [PDF](https://www.usenix.org/system/files/osdi26-cheng.pdf)

## 一句话结论

值得精读：SM 级任务图+内核内调度是可直接迁移的 mega-kernel 编译机制，且有真实多代 GPU 测量

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 9 | tGraph 以 SM 级任务/事件建模依赖，配合事件融合、线性化与 JIT/AOT 混合调度，机制具体可迁移 |
| 方向契合 | 25% | 10 | 正中 LLM serving + 编译/kernel + 多 GPU 通信重叠，属读者核心方向 |
| 实验可信 | 20% | 9 | A100/H100/B200 真实测量，对比 vLLM/SGLang，含流水线、通信重叠、编译阶段消融 |
| 新意 | 15% | 8 | 首个自动 mega-kernel 编译器+运行时，相对手工 mega-kernel 与 kernel-per-op 有实质增量 |

## 要解决的问题

kernel-per-operator 执行模型带来 kernel 屏障、无法跨算子流水线与细粒度计算通信重叠、启动开销大

## 详细介绍

MPK 将多 GPU 模型推理自动编译成单个持久 mega-kernel。核心是 SM 级任务图 tGraph：把算子分解为 SM 级任务、用事件表达细粒度依赖，经事件融合/归一化/线性化压缩，再由内核内 worker/scheduler 运行时以事件驱动、JIT+AOT 混合调度执行。在 A100/H100/B200 上对 vLLM/SGLang 取得 1.0–1.7× 延迟降低，8 卡 1.1–1.4× 加速。

## 机制要点

- tGraph 以 SM 级任务与事件表达细粒度依赖，暴露跨算子并行
- 事件融合+归一化+线性化把同步事件压缩 37–118×、存储降 4.4–15×
- 内核内 worker/scheduler 事件驱动运行时，JIT/AOT 混合调度兼顾负载均衡与低开销
- 分页共享内存+跨任务软件流水线实现跨算子预取

## 实验 / 数据

5 模型×A100/H100/B200，BS1–16；Qwen3-8B 单 token 14.5ms→12.5ms（硬件下界约10ms）；8×H100 对 SGLang/vLLM 1.1–1.4×；跨任务流水线 1.2–1.3×，通信重叠 1.1×

## 局限

离线批量推理、prompt 仅 64 token；按 batch size 预生成多份 tGraph；寄存器按最大任务固定

## 对读者的启发

用 SM 级任务图+事件驱动内核内调度替代 kernel 屏障，可同时获得跨算子流水线与细粒度计算通信重叠

## 元信息

- **作者**：Xinhao Cheng, Zhihao Zhang, Yu Zhou, Jianan Ji, Jinchen Jiang, Zepeng Zhao, Ziruo Xiao, Zihao Ye, Yingyi Huang, Ruihang Lai, Hongyi Jin, Bohan Hou, Mengdi Wu, Yixin Dong, Anthony Yip, Zihao Ye, Songting Wang, Wenqin Yang, Xupeng Miao, Tianqi Chen, Zhihao Jia
- **标签**：`mega-kernel` `compiler` `cuda`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"id": "osdi26-cheng", "title": "MPK: A Compiler and Runtime for Mega-Kernelizing Tensor Programs", "url": "https://www.usenix.org/conference/osdi26/presentation/cheng", "pdf": "https://www.usenix.org/system/files/osdi26-cheng.pdf", "code": "", "venue": "OSDI 2026", "section": "infra", "topic": "AI Compiler & Kernels", "tags": ["mega-kernel", "compiler", "cuda"], "score": 9.1, "score_source": "deep", "model_score": 9.0, "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 9.0, "reason": "tGraph 以 SM 级任务/事件建模依赖，配合事件融合、线性化与 JIT/AOT 混合调度，机制具体可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 10.0, "reason": "正中 LLM serving + 编译/kernel + 多 GPU 通信重叠，属读者核心方向"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "A100/H100/B200 真实测量，对比 vLLM/SGLang，含流水线、通信重叠、编译阶段消融"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "首个自动 mega-kernel 编译器+运行时，相对手工 mega-kernel 与 kernel-per-op 有实质增量"}], "red_flags": [], "verdict": "值得精读：SM 级任务图+内核内调度是可直接迁移的 mega-kernel 编译机制，且有真实多代 GPU 测量", "problem": "kernel-per-operator 执行模型带来 kernel 屏障、无法跨算子流水线与细粒度计算通信重叠、启动开销大", "summary": "MPK 将多 GPU 模型推理自动编译成单个持久 mega-kernel。核心是 SM 级任务图 tGraph：把算子分解为 SM 级任务、用事件表达细粒度依赖，经事件融合/归一化/线性化压缩，再由内核内 worker/scheduler 运行时以事件驱动、JIT+AOT 混合调度执行。在 A100/H100/B200 上对 vLLM/SGLang 取得 1.0–1.7× 延迟降低，8 卡 1.1–1.4× 加速。", "method": ["tGraph 以 SM 级任务与事件表达细粒度依赖，暴露跨算子并行", "事件融合+归一化+线性化把同步事件压缩 37–118×、存储降 4.4–15×", "内核内 worker/scheduler 事件驱动运行时，JIT/AOT 混合调度兼顾负载均衡与低开销", "分页共享内存+跨任务软件流水线实现跨算子预取"], "results": "5 模型×A100/H100/B200，BS1–16；Qwen3-8B 单 token 14.5ms→12.5ms（硬件下界约10ms）；8×H100 对 SGLang/vLLM 1.1–1.4×；跨任务流水线 1.2–1.3×，通信重叠 1.1×", "limitations": "离线批量推理、prompt 仅 64 token；按 batch size 预生成多份 tGraph；寄存器按最大任务固定", "takeaway": "用 SM 级任务图+事件驱动内核内调度替代 kernel 屏障，可同时获得跨算子流水线与细粒度计算通信重叠", "date": "2026-12-06"} -->
