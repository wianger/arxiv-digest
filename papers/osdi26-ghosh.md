# GraCE: Unlocking CUDA Graphs with Compiler Support for ML Workloads

> **日期**：2026-12-17 · **分数**：8.65/10（全文深读） · **主题**：AI Compiler & Kernels · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/ghosh) · [PDF](https://www.usenix.org/system/files/osdi26-ghosh.pdf)

## 一句话结论

值得读：机制清晰、真实 H100 测量充分、有开源 artifact，是 CUDA Graph 编译器支持的代表性工作

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 8.5 | CGCT 通过 IR 重写把 CPU 标量或张量搬到 GPU，PI 用指针间接寻址把数据拷贝变成 8B 指针拷贝，SCG 在慢路径做代价分析；机制具体且可迁移 |
| 方向契合 | 25% | 9 | 属于 ML 编译器与 GPU 运行时栈，直接针对 kernel launch 瓶颈和 CUDA Graph 部署，正中编译与 kernel 方向 |
| 实验可信 | 20% | 9 | 在 H100 和 A6000 上实测 25 个 TorchBench、HuggingFace、TIMM 负载，含 TP-1/2/4 与逐项消融，拷贝量从 1GB 降到 312B |
| 新意 | 15% | 8 | 相对 PyTorch2 与 Grape 有实质增量：自动 IR 修复、PTX 级指针间接寻址、prelude kernel 配合 cudaGraphKernelNodeSetParam，且无需人工改动 |

## 要解决的问题

CUDA Graph 因参数按值捕获、CPU 驻留标量或张量、同步拷贝等约束难以部署，且盲目部署会因参数拷贝开销反而变慢

## 详细介绍

GraCE 在 PyTorch2 编译栈上做三项优化：CGCT 分析 InductorIR 并重写字节码，把 CPU 标量或张量搬到 GPU，以扩大可捕获范围；PI 通过指针间接寻址把参数数据拷贝变成 8 字节指针拷贝，JIT kernel 改 PTX，厂商 kernel 用 prelude kernel 配合 cudaGraphKernelNodeSetParam；SCG 在编译期做代价分析，选择性启用 CG。25 个负载上相对 PyTorch2-CG 几何平均加速 29%、最高 3.36×，TP-4 下最高 3.48×，且不再出现性能回退。

## 机制要点

- CGCT 用 debug metadata 回溯 IR，自动把 CPU 标量或张量搬到 GPU，XLNET-I 的 CG 覆盖率从 0 升到 99.28%
- PI 对 Triton kernel 做 PTX 级指针间接寻址，对 cuBLAS 等不可变 kernel 用 prelude kernel 配合 cudaGraphKernelNodeSetParam 更新参数
- SCG 在慢路径对三种配置做 profiling，避免 EOS 等负载 29% 的性能回退，并减少 15% 峰值显存

## 实验 / 数据

H100 NVL 与 4×H100 NVLink，25 个负载，相对 PyTorch2-CG 几何平均 29%、最高 3.36×；TP-4 下 XLNET 3.48×；拷贝量 1GB 降到 312B；编译时间增加 2.21×

## 局限

编译时间平均增加 2.21×（最差 3.2×），依赖 CUDA 12.4+ 设备端参数更新 API，且未与 Grape 做定量对比

## 对读者的启发

把参数按值捕获的约束转化为指针间接寻址，并用编译期 profiling 决定是否启用硬件特性，这一思路可迁移到其他图捕获或持久化 kernel 场景

## 元信息

- **作者**：Abhishek Ghosh, Ajay Nayak, Ashish Panwar, Arkaprava Basu
- **标签**：`cuda-graph` `compiler` `kernel-launch`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"id": "osdi26-ghosh", "title": "GraCE: Unlocking CUDA Graphs with Compiler Support for ML Workloads", "url": "https://www.usenix.org/conference/osdi26/presentation/ghosh", "pdf": "https://www.usenix.org/system/files/osdi26-ghosh.pdf", "code": "", "venue": "OSDI 2026", "section": "infra", "topic": "AI Compiler & Kernels", "tags": ["cuda-graph", "compiler", "kernel-launch"], "score": 8.65, "score_source": "deep", "model_score": 8.6, "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 8.5, "reason": "CGCT 通过 IR 重写把 CPU 标量或张量搬到 GPU，PI 用指针间接寻址把数据拷贝变成 8B 指针拷贝，SCG 在慢路径做代价分析；机制具体且可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "属于 ML 编译器与 GPU 运行时栈，直接针对 kernel launch 瓶颈和 CUDA Graph 部署，正中编译与 kernel 方向"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "在 H100 和 A6000 上实测 25 个 TorchBench、HuggingFace、TIMM 负载，含 TP-1/2/4 与逐项消融，拷贝量从 1GB 降到 312B"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "相对 PyTorch2 与 Grape 有实质增量：自动 IR 修复、PTX 级指针间接寻址、prelude kernel 配合 cudaGraphKernelNodeSetParam，且无需人工改动"}], "red_flags": [], "verdict": "值得读：机制清晰、真实 H100 测量充分、有开源 artifact，是 CUDA Graph 编译器支持的代表性工作", "problem": "CUDA Graph 因参数按值捕获、CPU 驻留标量或张量、同步拷贝等约束难以部署，且盲目部署会因参数拷贝开销反而变慢", "summary": "GraCE 在 PyTorch2 编译栈上做三项优化：CGCT 分析 InductorIR 并重写字节码，把 CPU 标量或张量搬到 GPU，以扩大可捕获范围；PI 通过指针间接寻址把参数数据拷贝变成 8 字节指针拷贝，JIT kernel 改 PTX，厂商 kernel 用 prelude kernel 配合 cudaGraphKernelNodeSetParam；SCG 在编译期做代价分析，选择性启用 CG。25 个负载上相对 PyTorch2-CG 几何平均加速 29%、最高 3.36×，TP-4 下最高 3.48×，且不再出现性能回退。", "method": ["CGCT 用 debug metadata 回溯 IR，自动把 CPU 标量或张量搬到 GPU，XLNET-I 的 CG 覆盖率从 0 升到 99.28%", "PI 对 Triton kernel 做 PTX 级指针间接寻址，对 cuBLAS 等不可变 kernel 用 prelude kernel 配合 cudaGraphKernelNodeSetParam 更新参数", "SCG 在慢路径对三种配置做 profiling，避免 EOS 等负载 29% 的性能回退，并减少 15% 峰值显存"], "results": "H100 NVL 与 4×H100 NVLink，25 个负载，相对 PyTorch2-CG 几何平均 29%、最高 3.36×；TP-4 下 XLNET 3.48×；拷贝量 1GB 降到 312B；编译时间增加 2.21×", "limitations": "编译时间平均增加 2.21×（最差 3.2×），依赖 CUDA 12.4+ 设备端参数更新 API，且未与 Grape 做定量对比", "takeaway": "把参数按值捕获的约束转化为指针间接寻址，并用编译期 profiling 决定是否启用硬件特性，这一思路可迁移到其他图捕获或持久化 kernel 场景", "date": "2026-12-17"} -->
