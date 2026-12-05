# CoPilotIO: CPU as a Co-Pilot for GPU I/O to Free GPU Compute

> **日期**：2026-12-05 · **分数**：8.55/10（全文深读） · **主题**：Storage, Network & Data Infra · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/chen-guanyi) · [PDF](https://www.usenix.org/system/files/osdi26-chen-guanyi.pdf)

## 一句话结论

值得读：机制清晰、真实硬件测量充分，是 GPU 存储 I/O 栈少见的 CPU-GPU 协同设计，对 KV offload/MoE 推理有直接借鉴

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 8.5 | split SQ/CQ（SQ 在 GPU、CQ 在 CPU）+ cuda::barrier 硬件屏障 + 无锁 barrier-table + CQ 自适应 CPU/GPU 协同轮询，机制具体可迁移 |
| 方向契合 | 25% | 9 | GPU I/O 引擎，直接服务 MoE 推理、DLRM、KV cache offload 等 LLM serving 场景，正中存储/推理栈 |
| 实验可信 | 20% | 8.5 | A100/H800 + 4×Samsung 990 Pro 真实测量，对比 BaM/AGILE/GDS，含 stall、吞吐、延迟、GoFS、MoE、DLRM 消融 |
| 新意 | 15% | 8 | 相对 BaM/AGILE 把轮询从 GPU 移到 CPU 并用硬件屏障通知，是明确的架构增量而非全新范式 |

## 要解决的问题

GPU 内存受限需从 SSD 按需取数，CPU-centric 吞吐低、GPU-centric 轮询浪费 GPU 算力并造成多级 stall

## 详细介绍

CoPilotIO 提出 CPU 作为 GPU I/O 副驾的异步 I/O 引擎：GPU 直接填 SQ 发起按需 I/O，CPU 用 SPDK 式用户态库轮询 CQ，通过 cuda::barrier 与无锁 barrier-table 通知 GPU，并用 CQ 积压量自适应在 CPU/GPU 间迁移轮询。在 A100/H800 上相比 BaM 减少 I/O stall 55.5%、饱和 PCIe 所需 SM 少 50%，GoFS 加速 17.4%，MoE 1.44×、DLRM 1.85×。

## 机制要点

- split SQ/CQ：SQ 留 GPU 低延迟提交，CQ 放 CPU 内存消除 inter-SM 访存争用
- cuda::barrier 硬件屏障让等待 warp 挂起，消除 intra/inter-warp 轮询 stall
- 按 CQ 积压阈值自适应在 CPU/GPU 间切换轮询，兼顾吞吐与算力

## 实验 / 数据

A100/H800+4×990 Pro；24 SM 饱和 25GB/s PCIe（BaM/AGILE 需 72+）；stall 降 55.5%；GoFS +17.4%，MoE 1.44×，DLRM 1.85×

## 局限

依赖充足 CPU 核做轮询，CPU 紧张时退化为 GPU-centric；纯顺序大块 I/O 收益有限；AGILE 在 GoFS/MoE 上未能对比

## 对读者的启发

把轮询这类无进展的忙等从 GPU 卸载到 CPU，并用硬件屏障做完成通知，是释放 GPU 算力的通用思路

## 元信息

- **作者**：Guanyi Chen, Qi Chen, Shu Yin, Jian Zhang
- **标签**：`gpu-io` `storage` `polling`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"id": "osdi26-chen-guanyi", "title": "CoPilotIO: CPU as a Co-Pilot for GPU I/O to Free GPU Compute", "url": "https://www.usenix.org/conference/osdi26/presentation/chen-guanyi", "pdf": "https://www.usenix.org/system/files/osdi26-chen-guanyi.pdf", "code": "", "venue": "OSDI 2026", "section": "infra", "topic": "Storage, Network & Data Infra", "tags": ["gpu-io", "storage", "polling"], "score": 8.55, "score_source": "deep", "model_score": 8.4, "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 8.5, "reason": "split SQ/CQ（SQ 在 GPU、CQ 在 CPU）+ cuda::barrier 硬件屏障 + 无锁 barrier-table + CQ 自适应 CPU/GPU 协同轮询，机制具体可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "GPU I/O 引擎，直接服务 MoE 推理、DLRM、KV cache offload 等 LLM serving 场景，正中存储/推理栈"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 8.5, "reason": "A100/H800 + 4×Samsung 990 Pro 真实测量，对比 BaM/AGILE/GDS，含 stall、吞吐、延迟、GoFS、MoE、DLRM 消融"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "相对 BaM/AGILE 把轮询从 GPU 移到 CPU 并用硬件屏障通知，是明确的架构增量而非全新范式"}], "red_flags": [], "verdict": "值得读：机制清晰、真实硬件测量充分，是 GPU 存储 I/O 栈少见的 CPU-GPU 协同设计，对 KV offload/MoE 推理有直接借鉴", "problem": "GPU 内存受限需从 SSD 按需取数，CPU-centric 吞吐低、GPU-centric 轮询浪费 GPU 算力并造成多级 stall", "summary": "CoPilotIO 提出 CPU 作为 GPU I/O 副驾的异步 I/O 引擎：GPU 直接填 SQ 发起按需 I/O，CPU 用 SPDK 式用户态库轮询 CQ，通过 cuda::barrier 与无锁 barrier-table 通知 GPU，并用 CQ 积压量自适应在 CPU/GPU 间迁移轮询。在 A100/H800 上相比 BaM 减少 I/O stall 55.5%、饱和 PCIe 所需 SM 少 50%，GoFS 加速 17.4%，MoE 1.44×、DLRM 1.85×。", "method": ["split SQ/CQ：SQ 留 GPU 低延迟提交，CQ 放 CPU 内存消除 inter-SM 访存争用", "cuda::barrier 硬件屏障让等待 warp 挂起，消除 intra/inter-warp 轮询 stall", "按 CQ 积压阈值自适应在 CPU/GPU 间切换轮询，兼顾吞吐与算力"], "results": "A100/H800+4×990 Pro；24 SM 饱和 25GB/s PCIe（BaM/AGILE 需 72+）；stall 降 55.5%；GoFS +17.4%，MoE 1.44×，DLRM 1.85×", "limitations": "依赖充足 CPU 核做轮询，CPU 紧张时退化为 GPU-centric；纯顺序大块 I/O 收益有限；AGILE 在 GoFS/MoE 上未能对比", "takeaway": "把轮询这类无进展的忙等从 GPU 卸载到 CPU，并用硬件屏障做完成通知，是释放 GPU 算力的通用思路", "date": "2026-12-05"} -->
