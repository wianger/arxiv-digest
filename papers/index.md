# 论文库 · AI Infra 精选

> 由 arxiv-digest 自动维护 · 共 **101** 篇 · 最近更新 2026-12-04

## 主题概览

| 主题 | 篇数 | 最近一篇 | 最高分 |
|---|---|---|---|
| LLM Serving & Inference | 46 | 2026-12-04 | 8.78 · [Cadence: Regulating the Speculation Externality…](2612.04294.md) |
| AI Compiler & Kernels | 15 | 2026-12-02 | 9.2 · [FLAMIA: FLAsh MIcroscaling Attention for Fast a…](2611.03344.md) |
| Training & Distributed Systems | 15 | 2026-12-03 | 8.7 · [Different Parallelism, Same Bits: Bitwise-Consi…](2611.37869.md) |
| Agent Runtime & Sandbox | 8 | 2026-11-07 | 8.7 · [Octopus: One Brain, Many Branches for Latent-KV…](2611.06956.md) |
| LLM, Agents & Reasoning | 8 | 2026-12-03 | 8.65 · [Taught Alike, Graded Alike: Why Better Models M…](2612.02380.md) |
| GPU & Accelerator Systems | 4 | 2026-11-20 | 8.7 · [Dissecting an Unexplored SASS Control-Code Fiel…](2611.24437.md) |
| Storage, Network & Data Infra | 3 | 2026-12-03 | 8.55 · [UltraSim: Simulating Large-Scale AI Clusters at…](2612.00096.md) |
| ML Models & Methods | 2 | 2026-12-02 | 8.6 · [Are AI Watermarks Valid?](2611.41706.md) |

## 2026 年 12 月（24 篇）

| 日期 | 分数 | 分项 | 主题 | 论文 | 一句话 |
|---|---|---|---|---|---|
| 2026-12-04 | 8.78 | 机 8.5 · 契 9.5 · 实 9 · 新 8 | LLM Serving & Inference | [Cadence: Regulating the Speculation Externality in LLM Serving](https://arxiv.org/abs/2612.04294) · [详情](2612.04294.md) | 值得读：把SD的批内公平性问题讲成可证明的延迟约束机制，真实硬件测量扎实，可直接迁移到serving调度 |
| 2026-12-04 | 8.78 | 机 8.5 · 契 9.5 · 实 9 · 新 8 | LLM Serving & Inference | [Far, Not Just Long: What Limits Long-Context Speculative Decoding](https://arxiv.org/abs/2612.03576) · [详情](2612.03576.md) | 机制清晰、测量扎实、有真实 serving 加速，长上下文推理方向值得精读 |
| 2026-12-04 | 8.65 | 机 8.5 · 契 9 · 实 9 · 新 8 | LLM Serving & Inference | [Lightning Context Parallel](https://arxiv.org/abs/2612.04363) · [详情](2612.04363.md) | 值得读：机制清晰、真实B200测量充分、可直接借鉴到长上下文推理的kernel内通信融合 |
| 2026-12-03 | 8.65 | 洞 9 · 重 9 · 证 8 · 新 8 | LLM, Agents & Reasoning | [Taught Alike, Graded Alike: Why Better Models Make the Same Mistakes](https://arxiv.org/abs/2612.02380) · [详情](2612.02380.md) | 值得读：对评估方法论是实质性一击，统一机制清晰且给出可操作修正。 |
| 2026-12-03 | 8.55 | 机 8.5 · 契 9 · 实 8.5 · 新 8 | LLM Serving & Inference | [SealKV: Accurate Low-Bit KV Compression for Faster LLM Inference](https://arxiv.org/abs/2612.02036) · [详情](2612.02036.md) | 值得读：机制具体、有真实硬件端到端加速，是 KV cache 低比特压缩少见的精度-内存-速度三赢工作 |
| 2026-12-03 | 8.55 | 机 8.5 · 契 9 · 实 8.5 · 新 8 | Storage, Network & Data Infra | [UltraSim: Simulating Large-Scale AI Clusters at Packet Level on GPUs](https://arxiv.org/abs/2612.00096) · [详情](2612.00096.md) | 值得读：把'通信调度可预知'转化为GPU并行仿真的机制清晰，真实硬件测量与强baseline齐全，对集群配置探索直接可用 |
| 2026-12-03 | 8.43 | 机 8.5 · 契 9 · 实 7.5 · 新 8.5 | Training & Distributed Systems | [Half a Bit per Parameter: How Much Optimizer State Does Training Need to Survive a Failed GPU?](https://arxiv.org/abs/2612.00416) · [详情](2612.00416.md) | 值得读：容错训练中优化器状态恢复的机制与量化权衡清晰，有真实硬件测量 |
| 2026-12-03 | 8.4 | 洞 8.5 · 重 8 · 证 7.5 · 新 8 | LLM, Agents & Reasoning · NeurIPS 2026 | [Knowing Without Saying: How Contextual Evidence Survives but Fails to Surface in Transformers](https://arxiv.org/abs/2612.00761) · [详情](2612.00761.md) | 值得读：把知识冲突重新定义为晚期读出失败，并给出可操作的因果干预证据，对可解释性与忠实性研究有直接启发。 |
| 2026-12-03 | 8.4 | 洞 8.5 · 重 8 · 证 7.5 · 新 8 | LLM, Agents & Reasoning · NeurIPS 2026 | [Language Models Solve a Classic Theory-of-Mind Task Using Domain-General Mechanisms for Divergence Detection](https://arxiv.org/abs/2611.40194) · [详情](2611.40194.md) | 值得读：把 ToM 争论从行为层拉到机制层，给出可复用的'分歧检测'通用部件证据。 |
| 2026-12-03 | 8.25 | 机 8 · 契 9 · 实 8 · 新 8 | LLM Serving & Inference | [SpecRouter: Reusable Payoff Prediction for Cost-Aware Speculative Decoding](https://arxiv.org/abs/2612.00644) · [详情](2612.00644.md) | 值得读：机制清晰可迁移（离线反事实标签+payoff/cost解耦），有真实多硬件测量，是speculative decoding路由的扎… |
| 2026-12-03 | 8.1 | 机 8 · 契 9 · 实 8 · 新 7 | LLM Serving & Inference | [AttnEx: Sparse-Attention Indexing with Per-Layer Head Allocation and Streaming Top-k](https://arxiv.org/abs/2612.01233) · [详情](2612.01233.md) | 值得读：机制清晰、真实硬件测量扎实，是长上下文serving中indexer层面的可迁移优化。 |
| 2026-12-02 | 8.6 | — | ML Models & Methods | [Are AI Watermarks Valid?](https://arxiv.org/abs/2611.41706) · [详情](2611.41706.md) | 值得读：把水印的统计有效性从理论承诺拉回部署现实，问题定义清晰、证据扎实，对评估与安全方向有直接启发。 |
| 2026-12-02 | 8.3 | — | LLM Serving & Inference | [PrefixChain: Compact Prefix Caching for Hybrid LLMs](https://arxiv.org/abs/2611.40264) · [详情](2611.40264.md) | 机制具体、真实 GPU 测量扎实，是混合 LLM 前缀缓存方向值得精读的系统工作。 |
| 2026-12-02 | 8.2 | — | LLM, Agents & Reasoning | [No Reset: Evaluating and Training Persistent Agents on Task Sequences](https://arxiv.org/abs/2611.41417) · [详情](2611.41417.md) | 问题定义清晰、配对实验干净、跨域迁移证据强，值得精读。 |
| 2026-12-02 | 8.2 | — | LLM, Agents & Reasoning | [PhoneBench: Phone Agents Ace Existing Benchmarks but Fail Everyday Tasks](https://arxiv.org/abs/2611.41383) · [详情](2611.41383.md) | 值得读：揭示现有手机 benchmark 饱和假象与 grader 缺陷，问题定义清晰、证据扎实，是 agent 评估方向的高价值工作。 |
| 2026-12-02 | 8.2 | — | LLM Serving & Inference | [IndexServe: Disaggregating the Indexer as a Service for Efficient Sparse-Attention LLM Serving](https://arxiv.org/abs/2611.41127) · [详情](2611.41127.md) | 机制清晰、真实硬件测量扎实，是稀疏注意力 serving 中值得读的系统工作。 |
| 2026-12-02 | 8.2 | — | AI Compiler & Kernels | [Teal: Verifiable Kernel Compilation through Instruction-Centric Lifting](https://arxiv.org/abs/2611.41077) · [详情](2611.41077.md) | 机制抽象清晰、SMT 静态验证有真价值，是编译器/kernel 方向值得精读的一篇。 |
| 2026-12-02 | 8.2 | — | LLM Serving & Inference | [ZenMargin: Margin-Refined Two-Limb FP4 Attention for Long-Context Language Models](https://arxiv.org/abs/2611.39144) · [详情](2611.39144.md) | 机制清晰、真实硬件测量充分、有开源 kernel，是 4-bit 注意力系统设计值得精读的一篇。 |
| 2026-12-01 | 8.7 | — | Training & Distributed Systems | [Different Parallelism, Same Bits: Bitwise-Consistent LLM Reinforcement Learning with Unimatch](https://arxiv.org/abs/2611.37869) · [详情](2611.37869.md) | 机制洞察清晰、真实 30B MoE 系统测量扎实，是 RL 训练基础设施值得精读的一篇。 |
| 2026-12-01 | 8.4 | — | LLM Serving & Inference | [DMTP: A Better First Token for Block Drafting via MTP](https://arxiv.org/abs/2611.37561) · [详情](2611.37561.md) | 机制简洁、可组合，且有真实多卡 serving 吞吐数据，投机解码方向值得一读。 |
| 2026-12-01 | 8.2 | — | LLM, Agents & Reasoning | [Spontaneous reasoning reorders language models' gains from chain-of-thought](https://arxiv.org/abs/2611.37660) · [详情](2611.37660.md) | 对 CoT 增益测量方法的一次扎实审计，凡引用 CoT 收益结论者都值得读。 |
| 2026-12-01 | 8.2 | — | LLM, Agents & Reasoning | [When Does Temporal Grounding Help Video Reasoning?](https://arxiv.org/abs/2611.37452) · [详情](2611.37452.md) | 提出一个被忽视的关键问题与可复用的诊断指标，实验扎实、结论有反直觉价值，值得精读。 |
| 2026-12-01 | 8.2 | — | Training & Distributed Systems | [Pacemaker: Keeping Training Fed in Long-Horizon Agentic RL via Progress-Driven Training-Rollout Co-Orchestration](https://arxiv.org/abs/2611.37166) · [详情](2611.37166.md) | 机制闭环清晰、真实大集群测量扎实，是 agentic RL 训练系统值得精读的一篇。 |
| 2026-12-01 | 8.2 | — | LLM Serving & Inference | [WEAVE: Compressing State Changes Along Native Evolution in Linear Attention LLMs](https://arxiv.org/abs/2611.36893) · [详情](2611.36893.md) | 机制清晰、有真实 serving 测量与端到端收益，线性注意力状态压缩方向值得精读。 |

## 2026 年 11 月（58 篇）

| 日期 | 分数 | 分项 | 主题 | 论文 | 一句话 |
|---|---|---|---|---|---|
| 2026-11-30 | 7.7 | — | LLM, Agents & Reasoning · NeurIPS 2026 | [Collective Intelligence or Collective Error? Social-Epistemic Dynamics in Diverse Multi-Agent Societies](https://arxiv.org/abs/2611.35547) · [详情](2611.35547.md) | 把「多样性崇拜」拆成可测量的社会影响机制，问题定义清晰、结论有警示价值，值得一读。 |
| 2026-11-30 | 7.6 | — | Training & Distributed Systems | [SpecZip: Efficient Speculative Drafter Training on Compressed Hidden-State Caches](https://arxiv.org/abs/2611.35534) · [详情](2611.35534.md) | 机制清晰、有真实硬件测量与端到端数字，投机解码训练基础设施方向值得一读。 |
| 2026-11-28 | 8.6 | — | ML Models & Methods | [Stable Gated DeltaNet-2: Understanding and Mitigating Recurrent State Instability](https://arxiv.org/abs/2611.34051) · [详情](2611.34051.md) | 对线性注意力/循环状态稳定性有真机制洞察和理论保证，值得读；但属架构层修补，影响面有限。 |
| 2026-11-27 | 8.2 | — | LLM Serving & Inference | [PipeAxes: Decoupling Compute and Communication Granularities for Pipeline-Parallel LLM Serving](https://arxiv.org/abs/2611.34615) · [详情](2611.34615.md) | 机制清晰、真实硬件测量充分，解耦计算与通信粒度的思路可迁移，值得精读。 |
| 2026-11-26 | 8.7 | — | Training & Distributed Systems | [Generalized Tensor Parallelism: Powering Trillion-Parameter LLM Training at 10+ EFLOP/s](https://arxiv.org/abs/2611.32057) · [详情](2611.32057.md) | NVIDIA 出品、机制清晰、超大规模真实测量且已开源，训练系统方向强烈值得读。 |
| 2026-11-26 | 8.6 | — | LLM Serving & Inference | [LoomKV: Lossless KV Cache Compression from GPU Memory to SSD for LLM Serving](https://arxiv.org/abs/2611.32954) · [详情](2611.32954.md) | 机制具体、真实硬件测量充分、与 vLLM/LMCache 集成可复现，KV cache 方向值得精读。 |
| 2026-11-26 | 8.6 | — | AI Compiler & Kernels | [Joule is FLOP: Optimizing Tensor-Core Kernels Beyond Latency Hiding at the GPU Power Wall](https://arxiv.org/abs/2611.32440) · [详情](2611.32440.md) | 机制清晰、真实硬件测量扎实，把功耗墙纳入 kernel 设计空间，值得精读。 |
| 2026-11-25 | 8.6 | — | LLM Serving & Inference | [Fast 4-bit KV-Cache Decoding on Hopper GPUs: Why Existing Kernels Are Slow and How to Fix Them](https://arxiv.org/abs/2611.30027) · [详情](2611.30027.md) | 机制诊断扎实、H200 真实测量与 vLLM 端到端数据齐全，是低比特 KV 解码值得精读的系统工作。 |
| 2026-11-24 | 8.7 | — | AI Compiler & Kernels | [Weave: Routing-Adaptive Runtime Warp Scheduling for MoE Megakernels](https://arxiv.org/abs/2611.27765) · [详情](2611.27765.md) | 机制具体、三平台真实硬件测量充分，是 MoE 推理系统值得精读的 warp 级调度工作。 |
| 2026-11-23 | 8.2 | — | Training & Distributed Systems | [CTRL: Concurrent Training and Rollout for LLM Reinforcement Learning via GPU Co-Residency](https://arxiv.org/abs/2611.27119) · [详情](2611.27119.md) | 机制具体、三平台真实测量充分，是 RL 训练系统里值得读的共驻设计。 |
| 2026-11-21 | 8.8 | — | AI Compiler & Kernels | [Accelerating Mixture of Block Attention via Dynamic Routing, KV-Centric Execution and Runtime Pipelining](https://arxiv.org/abs/2611.26268) · [详情](2611.26268.md) | 机制具体、有真实 Hopper 测量与消融，是值得读的稀疏注意力系统 co-design 工作。 |
| 2026-11-21 | 8.6 | — | LLM Serving & Inference | [FrontierReplay: Split-Free Exact Prefix Caching for Hybrid Language Models](https://arxiv.org/abs/2611.26020) · [详情](2611.26020.md) | 机制清晰、真实硬件测量充分、有开源实现基础，是混合模型 serving 值得精读的系统工作。 |
| 2026-11-20 | 8.7 | — | GPU & Accelerator Systems | [Dissecting an Unexplored SASS Control-Code Field: Barrier Exemption and Programmable Warp Priority](https://arxiv.org/abs/2611.24437) · [详情](2611.24437.md) | 机制逆向扎实、真实硬件测量充分、可直接迁移到 kernel 与推理优化，非常值得读。 |
| 2026-11-19 | 8.2 | — | Training & Distributed Systems | [TAILROLL: Tail-Aware Rollout Acceleration for RL-Based LLM Post-Training](https://arxiv.org/abs/2611.22206) · [详情](2611.22206.md) | 机制清晰、真实 NPU 测量扎实，RL rollout 调度方向值得精读，尤其迁移与终止的设计取舍。 |
| 2026-11-18 | 8.2 | — | Storage, Network & Data Infra | [GNoF: A Low-SM-Overhead GPU-Native NVMe-over-Fabrics Completion Path for Data-Intensive GPU Workloads](https://arxiv.org/abs/2611.21288) · [详情](2611.21288.md) | 机制具体、真实硬件测量扎实、还诚实报告 bulk staging 更快的区间，GPU 直连远端存储方向值得精读。 |
| 2026-11-17 | 8.7 | — | AI Compiler & Kernels | [Compiling Specialized GPU-Initiated Networking](https://arxiv.org/abs/2611.18145) · [详情](2611.18145.md) | 机制具体、真实多卡测量扎实，是通信-编译交叉方向值得精读的系统工作。 |
| 2026-11-17 | 8.7 | — | Training & Distributed Systems | [Zero-SM NCCL: A Systematic Guide to Designing and Deploying SM-Free GPU Communication](https://arxiv.org/abs/2611.18075) · [详情](2611.18075.md) | 机制清晰、真实硬件端到端测量扎实，还给出负面结论与适用边界，是通信/训练系统方向值得精读的一篇。 |
| 2026-11-16 | 8.6 | — | AI Compiler & Kernels | [User-Schedulable Approximations for Quantized Tensor Programs](https://arxiv.org/abs/2611.17526) · [详情](2611.17526.md) | 机制清晰、真实硬件测量扎实、代码量对比有说服力，量化 kernel 生成方向值得精读。 |
| 2026-11-14 | 8.3 | — | AI Compiler & Kernels | [MegaOps: A Kernel Overlapping Framework with PyTorch-like Modularity and Megakernel Performance](https://arxiv.org/abs/2611.16248) · [详情](2611.16248.md) | 机制清晰、真实硬件测量充分，是 kernel 级重叠与 megakernel 替代路线的必读工作。 |
| 2026-11-13 | 8.6 | — | GPU & Accelerator Systems | [SlipStream: Enabling HBF for GPU Systems by Mitigating the Latency and SRAM Overheads](https://arxiv.org/abs/2611.14776) · [详情](2611.14776.md) | 机制清晰、有 cycle-level 真实模型测量与充分对比，HBF/近存预取方向值得精读。 |
| 2026-11-12 | 8.6 | — | LLM Serving & Inference | [One-Sided Expert-Parallel All-to-All for Mixture-of-Experts Inference over NVLink](https://arxiv.org/abs/2611.13188) · [详情](2611.13188.md) | 机制清晰、真实 Blackwell 测量充分、已进 FlashInfer/vLLM/SGLang，MoE 推理通信方向值得精读。 |
| 2026-11-12 | 8.2 | — | GPU & Accelerator Systems | [Exploiting What NVIDIA Profilers Hide: Fast and Accurate Analytical GPU Performance Modeling](https://arxiv.org/abs/2611.13762) · [详情](2611.13762.md) | 机制清晰、有真实硬件测量与强 baseline，做 GPU 建模/DSE 或 kernel 性能分析值得精读。 |
| 2026-11-12 | 8.2 | — | AI Compiler & Kernels | [Retargetable Compilation for Tensor Kernels via a Unified Layout Abstraction](https://arxiv.org/abs/2611.13741) · [详情](2611.13741.md) | 机制具体、三后端真实硬件测量齐全，是 retargetable 编译与 layout 求解方向值得精读的一篇。 |
| 2026-11-12 | 8.2 | — | LLM Serving & Inference | [ForeSpark: Joint Draft and Verification Budget Scheduling for Parallel Speculative Decoding](https://arxiv.org/abs/2611.13442) · [详情](2611.13442.md) | 机制具体、真实 serving 测量扎实，是并行投机解码调度值得读的一篇。 |
| 2026-11-12 | 8.2 | — | LLM Serving & Inference | [Placing LLM Lookup Tables by Per-Layer Prefetch Deadlines](https://arxiv.org/abs/2611.13413) · [详情](2611.13413.md) | 机制清晰、真实硬件测量扎实、有可迁移的 per-layer deadline 放置规则，值得读。 |
| 2026-11-11 | 8.7 | — | LLM Serving & Inference | [Evolving Infra: Agent-Adaptive LLM Serving at Scale](https://arxiv.org/abs/2611.12304) · [详情](2611.12304.md) | 机制清晰、真实硬件大规模测量充分，是 agent 负载下 PD 分离服务的重要系统工作，强烈值得读。 |
| 2026-11-11 | 8.5 | — | LLM Serving & Inference · HPCA 2027 | [A Per-Step Load-Balancing Engine for Expert-Parallel MoE Serving](https://arxiv.org/abs/2611.11402) · [详情](2611.11402.md) | 机制清晰、三种真实部署均有测量，是 MoE 服务负载均衡少见的可落地工作，值得精读。 |
| 2026-11-11 | 8.2 | — | LLM Serving & Inference | [RecoGEM: A Serving System for Production-Scale Generative Recommendation](https://arxiv.org/abs/2611.12296) · [详情](2611.12296.md) | 值得读：真实生产 GR 负载、机制具体、有端到端数字，是 LLM serving 假设失效的一个好案例。 |
| 2026-11-11 | 8.2 | — | LLM Serving & Inference | [Ostinato: Fast CPU-GPU MoE Inference for Local Agents via Resident Experts in Every Forward Pass](https://arxiv.org/abs/2611.11533) · [详情](2611.11533.md) | 机制具体、真实硬件与真实 agent 会话测量扎实，是本地异构 MoE 推理值得读的一篇。 |
| 2026-11-11 | 8.2 | — | LLM Serving & Inference | [Verify Before You Fetch: Reliable KV Cache Compression for LLM Inference](https://arxiv.org/abs/2611.11319) · [详情](2611.11319.md) | 机制清晰、有误差证书和真实 vLLM 测量，KV cache 压缩/卸载方向值得精读。 |
| 2026-11-10 | 8.7 | — | LLM Serving & Inference | [FOSCAR: Accelerating Decode Attention over 2- and 4-Bit KV Caches through Affine Folding](https://arxiv.org/abs/2611.09722) · [详情](2611.09722.md) | 机制清晰、真实双卡测量完整、已开源并集成 SGLang，低比特 KV 推理方向值得精读。 |
| 2026-11-10 | 8.6 | — | LLM Serving & Inference | [BitDecoding-FP4: Native FP4 KV Cache Decoding via Algorithm-System Co-Design](https://arxiv.org/abs/2611.09825) · [详情](2611.09825.md) | 机制具体、真实 B300 测量充分、有开源代码，是 FP4 KV 解码少见的算法-内核闭环工作，值得精读。 |
| 2026-11-10 | 8.2 | — | LLM Serving & Inference | [Nebula: Distributed Position-Independent Caching for LLM Serving](https://arxiv.org/abs/2611.09474) · [详情](2611.09474.md) | 机制具体、真实集群测量充分，是分布式 KV 缓存与 PIC 结合的好系统论文，值得精读。 |
| 2026-11-10 | 8.2 | — | Training & Distributed Systems | [RPEG: Training Reasoning Language Models Scalably and Cost-Effectively](https://arxiv.org/abs/2611.09207) · [详情](2611.09207.md) | 机制具体、有 256 卡真实测量与开源代码，是 RL 训练系统值得精读的一篇。 |
| 2026-11-10 | 8.2 | — | LLM Serving & Inference | [ISER-MoE: Dynamic In-Switch Replication of Hot Experts for Load Balancing in Expert-Parallel](https://arxiv.org/abs/2611.09008) · [详情](2611.09008.md) | 机制具体、有真实 GB300/Rubin 硬件测量与开源 PR，是 MoE 推理负载均衡值得精读的系统工作。 |
| 2026-11-09 | 8.2 | — | Training & Distributed Systems | [AutoParallel: Composable, PyTorch-Native Automatic Parallelism for Production Training](https://arxiv.org/abs/2611.08660) · [详情](2611.08660.md) | 机制具体、有真实 H100 端到端数据且已开源，是自动并行与 PyTorch 编译栈结合的重要工程论文，值得精读。 |
| 2026-11-07 | 8.7 | — | Agent Runtime & Sandbox | [Octopus: One Brain, Many Branches for Latent-KV Multi-Agent Reinforcement Learning](https://arxiv.org/abs/2611.06956) · [详情](2611.06956.md) | 机制具体、有真实 GPU 测量与消融，KV 分支/挂载与 DAG-RL 训练耦合值得精读。 |
| 2026-11-07 | 8.6 | — | Training & Distributed Systems | [KOSMOS: Self-scheduling Persistent Kernels for Communication-Compute Overlap](https://arxiv.org/abs/2611.07477) · [详情](2611.07477.md) | 机制清晰、真实硬件测量扎实，是通信-计算重叠方向值得精读的系统工作。 |
| 2026-11-07 | 8.2 | — | LLM Serving & Inference | [StrataFlux: Memory-Hierarchy-Native Low-Bit LLM Inference](https://arxiv.org/abs/2611.08363) · [详情](2611.08363.md) | 机制具体、有真实硬件测量与多组消融，是低比特推理与内存分层结合的可读系统工作。 |
| 2026-11-07 | 8.2 | — | LLM Serving & Inference | [FlashOffloading: Low-Latency KV Cache Offloading for Long-Context LLM Serving](https://arxiv.org/abs/2611.07542) · [详情](2611.07542.md) | 机制具体、有真实 NPU 端到端测量且已进 vLLM-Ascend，做 KV 卸载/长上下文服务的人值得精读。 |
| 2026-11-07 | 8.2 | — | GPU & Accelerator Systems | [Characterizing CUDA Locality Domains on Blackwell GPUs](https://arxiv.org/abs/2611.07535) · [详情](2611.07535.md) | 双 die GPU 局部性控制的扎实实测刻画，机制、数字、驱动修复俱全，值得读。 |
| 2026-11-06 | 8.7 | — | LLM Serving & Inference | [Shallow Encoding Emits Deep Memories](https://arxiv.org/abs/2611.06084) · [详情](2611.06084.md) | 机制清晰、有真实生产模型与硬件测量，是混合模型serving值得精读的系统+算法协同设计。 |
| 2026-11-06 | 8.7 | — | LLM Serving & Inference | [Runway Characters: Serving a 57B Video Diffusion Transformer for Real-Time Conversation](https://arxiv.org/abs/2611.05642) · [详情](2611.05642.md) | 值得读：真实生产系统、逐阶段 profiling 与可迁移的写时 KV cache 和融合通信机制，数字扎实。 |
| 2026-11-06 | 8.2 | — | AI Compiler & Kernels | [Systolic Linear Attention: Co-Designing Tile-Grouped Gated Delta Attention for TPUs](https://arxiv.org/abs/2611.06828) · [详情](2611.06828.md) | 硬件-算法协同设计的扎实案例，机制清晰、真实 TPU 大规模测量充分，值得读。 |
| 2026-11-06 | 8.1 | — | LLM Serving & Inference · NeurIPS 2026 | [vExpert: Virtualizing Expert Storage for Adaptive Load Balancing in Distributed MoE Inference](https://arxiv.org/abs/2611.06057) · [详情](2611.06057.md) | 机制具体、有真实集群测量和开源代码，MoE 推理负载均衡方向值得精读，但需注意收益依赖 PCIe 带宽与主机 DRAM 富余。 |
| 2026-11-05 | 8.2 | — | AI Compiler & Kernels | [Warpline: Binary-Level Tracing and Unified Evidence for Agentic GPU Kernel Optimization](https://arxiv.org/abs/2611.04331) · [详情](2611.04331.md) | 二进制级低扰动 tracing 机制具体、测量扎实，是 agentic kernel 优化里少见的真系统工作，值得读。 |
| 2026-11-05 | 8.2 | — | LLM Serving & Inference | [LoopKV: Loop-Aware KV Cache Compression for Serving Looped Transformers](https://arxiv.org/abs/2611.04137) · [详情](2611.04137.md) | 机制具体、有真实 GPU 测量与 vLLM 集成，是 looped 模型 serving 值得读的系统工作。 |
| 2026-11-05 | 7.9 | — | LLM Serving & Inference · NeurIPS 2026 | [Multi-layer Indexer: Overlapping Selection and Attention in DeepSeek Sparse Attention](https://arxiv.org/abs/2611.03768) · [详情](2611.03768.md) | 机制简单但切中真实生产瓶颈，有 H100 上 SGLang 实测与开源代码，值得读；但增益受 batch 大小限制。 |
| 2026-11-05 | 7.8 | — | Training & Distributed Systems | [TapeSAC: Automated, Pareto-Optimal Fine-Grained Memory Management for Large Model Training](https://arxiv.org/abs/2611.04897) · [详情](2611.04897.md) | 机制清晰、真实大模型多卡测量扎实，是训练显存管理值得读的系统工作。 |
| 2026-11-05 | 7.8 | — | Training & Distributed Systems | [FourSight: Stable FP4 RL Post-Training via Sequence Filtering and Sparse Channel Compensation](https://arxiv.org/abs/2611.04887) · [详情](2611.04887.md) | 机制诊断扎实、有真实多引擎多规模测量，做低比特 RL 训练/推理系统的人值得读。 |
| 2026-11-04 | 9.2 | — | AI Compiler & Kernels | [FLAMIA: FLAsh MIcroscaling Attention for Fast and Causally Safe Training on Blackwell](https://arxiv.org/abs/2611.03344) · [详情](2611.03344.md) | 机制、数值陷阱分析与真实 Blackwell 测量都扎实，低比特 attention 训练值得精读。 |
| 2026-11-04 | 8.6 | — | LLM Serving & Inference | [When Cache Pressure Becomes a Trap: Metastability in Agent Serving](https://arxiv.org/abs/2611.02543) · [详情](2611.02543.md) | 机制清晰、有真实 H200 干预实验与因果验证，是 agent serving 缓存稳定性少见的系统级分析，值得精读。 |
| 2026-11-04 | 8.2 | — | LLM Serving & Inference | [AttentionIndex: Accelerating Learned Sparse Attention with a Causal Inverted-File Index](https://arxiv.org/abs/2611.02508) · [详情](2611.02508.md) | 机制具体、有真实模型与 SGLang 端到端测量，是长上下文稀疏注意力选择环节值得读的系统工作。 |
| 2026-11-04 | 8.2 | — | LLM Serving & Inference | [FactorSpec: Serving Exact Relational Constraints as Speculative Drafts](https://arxiv.org/abs/2611.02297) · [详情](2611.02297.md) | 机制清晰、双引擎真实测量、约束即 drafter 的 insight 可迁移，值得精读。 |
| 2026-11-04 | 8.2 | — | LLM Serving & Inference | [CacheWeave: Learning to Recompute for Efficient Position-Independent KV Caching](https://arxiv.org/abs/2611.01735) · [详情](2611.01735.md) | 机制清晰、真实 GPU 测量充分，是 PIC/KV 复用方向值得精读的系统工作。 |
| 2026-11-03 | 7.8 | — | LLM Serving & Inference | [Latent Sparse Attention: Towards Subquadratic Ultra-Long Context Attention](https://arxiv.org/abs/2610.42147) · [详情](2610.42147.md) | 机制清晰、有真实 GPU 测量与开源代码，超长上下文 indexer 瓶颈的切入点值得读，但原生训练规模偏小。 |
| 2026-11-03 | 7.8 | — | LLM Serving & Inference | [HiState: Hierarchical Prefix Cache Management for Hybrid LLM Serving in Agentic Workloads](https://arxiv.org/abs/2610.41508) · [详情](2610.41508.md) | 机制清晰、有真实 trace 与 vLLM 实现，混合模型前缀缓存方向值得一读，但需自行核验 baseline 公平性。 |
| 2026-11-02 | 7.4 | — | Training & Distributed Systems | [bf16 Rounding Silently Discards Most RL Policy Updates: A Hidden Training-Inference Mismatch and an Unbiased One-Line Fix](https://arxiv.org/abs/2610.41073) · [详情](2610.41073.md) | 机制洞察扎实、修复极轻量且有真实测量，但属训练侧数值问题，与推理系统主线关联有限，值得快速精读。 |

## 2026 年 10 月（19 篇）

| 日期 | 分数 | 分项 | 主题 | 论文 | 一句话 |
|---|---|---|---|---|---|
| 2026-10-31 | 8.1 | — | LLM Serving & Inference · NeurIPS 2026 | [Why Speculative Decoding Works Better Than Predicted on Sparse MoE Models](https://arxiv.org/abs/2610.38981) · [详情](2610.38981.md) | 机制 insight 扎实、H100/B200 真实 profiling 数据充分，值得读；但偏测量与建模分析，系统新构建有限。 |
| 2026-10-31 | 7.8 | — | LLM Serving & Inference | [Only Accepted Tokens Count: An Energy Accounting of Speculative Decoding Under Latency Targets](https://arxiv.org/abs/2610.40287) · [详情](2610.40287.md) | 机制与测量都扎实、数字可迁移，值得读；但属测量/分析型工作，无新系统构建。 |
| 2026-10-31 | 7.8 | — | LLM Serving & Inference | [PhOSv1: Efficient Scaling of Model Sleeping on a Single Server for Autoscaling with GPU-Context Deduplication](https://arxiv.org/abs/2610.39999) · [详情](2610.39999.md) | 机制清晰、有真实 GPU 测量与开源代码，是 LLM serving 冷启动/多模型池化方向值得一读的系统工作。 |
| 2026-10-31 | 7.8 | — | LLM Serving & Inference | [DWISE: Denoising Workload-Informed Scheduling Engine](https://arxiv.org/abs/2610.39852) · [详情](2610.39852.md) | 机制清晰、有真实 SGLang 实现与多模型测量，dLLM serving 调度方向值得一读。 |
| 2026-10-31 | 7.8 | — | Agent Runtime & Sandbox | [Sandman: Building and Operating Sandboxes for Agentic Reinforcement Learning on Shared Kubernetes](https://arxiv.org/abs/2610.39711) · [详情](2610.39711.md) | 生产规模数据与运维教训扎实，机制清晰可迁移，值得读；但系统新意有限，偏经验报告。 |
| 2026-10-30 | 8.6 | — | Training & Distributed Systems | [The Endgame of FSDP Communication: Layout-Aware Collectives on Copy Engines, RDMA, and NVSwitch](https://arxiv.org/abs/2610.38228) · [详情](2610.38228.md) | 机制具体、真实 64-GPU 测量扎实，是 FSDP 通信栈值得精读的系统工作。 |
| 2026-10-30 | 8.3 | — | LLM Serving & Inference | [FlatCake: A Flat KVCache Storage Architecture for LLM Serving](https://arxiv.org/abs/2610.38355) · [详情](2610.38355.md) | 机制清晰、真实硬件与生产 trace 测量扎实，KV 存储布局与调度 insight 可迁移，值得精读。 |
| 2026-10-30 | 7.8 | — | LLM Serving & Inference | [ConfluxServe: Reconciling Resource Utilization and Parallelism Efficiency across Prefill and Decode in LLM Serving](https://arxiv.org/abs/2610.37810) · [详情](2610.37810.md) | 机制清晰、有真实 GPU 测量与 vLLM 实现，prefill/decode 异构并行这一思路值得读，但需自行核实实验细节。 |
| 2026-10-29 | 8.8 | — | AI Compiler & Kernels | [PipeLink: Contract-Guided Linking of GPU Kernel Components](https://arxiv.org/abs/2610.37200) · [详情](2610.37200.md) | 把链接器/重定位思想引入 GPU kernel 组件化，机制清晰、真实硬件测量扎实，AI Infra 系统方向很值得读。 |
| 2026-10-29 | 8.2 | — | Storage, Network & Data Infra | [Callosal: Rethinking the Kernel Page Cache for Disaggregated Storage and Memory](https://arxiv.org/abs/2610.36347) · [详情](2610.36347.md) | 系统机制清晰、有真实内核实现与交换机硬件测量，做存储/内存解耦与分布式一致性的值得精读。 |
| 2026-10-28 | 8.2 | — | Agent Runtime & Sandbox | [CVM-Store: A Secure Storage System for Confidential Virtual Machines](https://arxiv.org/abs/2610.34560) · [详情](2610.34560.md) | 机制具体、有真实 SEV-SNP 硬件测量与开源代码，做 CVM 存储/沙箱持久化的值得精读。 |
| 2026-10-28 | 7.8 | — | Agent Runtime & Sandbox | [I-HITL: Inalienable Human-in-the-Loop](https://arxiv.org/abs/2610.35835) · [详情](2610.35835.md) | 机制与形式化都扎实、有真实攻击实验，是 Agent 沙箱权限门控方向值得读的一篇。 |
| 2026-10-28 | 7.6 | — | Agent Runtime & Sandbox | [Shared Context, Separate Engines: Streaming Vision--Language Inference on Edge SoCs](https://arxiv.org/abs/2610.35309) · [详情](2610.35309.md) | 机制具体、三平台真实测量且开源，做异构执行环境与状态迁移的值得精读。 |
| 2026-10-27 | 7.2 | — | AI Compiler & Kernels | [Tile-Based Decompression in Compiled GPU Engines](https://arxiv.org/abs/2610.32695) · [详情](2610.32695.md) | 机制清晰、有真实 GPU 测量和开源代码，但属数据库编译执行方向，与 Agent 沙箱/编译栈仅弱相关，可按需选读。 |
| 2026-10-26 | 7.8 | — | Agent Runtime & Sandbox | [uGDS: A User-Space Development Kit for High-Performance GPU Direct Storage](https://arxiv.org/abs/2610.30868) · [详情](2610.30868.md) | 用户态 NVMe 控制路径 + 队列分区 + DMA 生命周期管理讲得具体、有真实硬件数字且开源，值得读。 |
| 2026-10-24 | 7.5 | — | AI Compiler & Kernels · NeurIPS 2026 | [Evaluating the Applicability of LLM Inference Optimizations on Apple Silicon](https://arxiv.org/abs/2610.31479) · [详情](2610.31479.md) | 机制级负面结果与 Metal 契约分析很值钱，适合做异构 runtime/编译移植的读者精读。 |
| 2026-10-23 | 6.8 | — | Agent Runtime & Sandbox | [HAWK: Heterogeneity-Aware KV Cache Transfer for Efficient GPU-NPU Phase-Disaggregated LLM Inference](https://arxiv.org/abs/2610.29873) · [详情](2610.29873.md) | 机制具体、有真实异构硬件测量，但增量偏工程化，适合关注 KV 传输与异构部署的读者速读。 |
| 2026-10-22 | 7.1 | — | AI Compiler & Kernels · NeurIPS 2026 | [BitMTP: When Multi-Token Prediction Meets Low-Bit Large Language Models](https://arxiv.org/abs/2610.28500) · [详情](2610.28500.md) | 系统机制（accepted-prefix 对齐 + 共享 KV 图重放）具体可迁移，有真实 GPU 测量与消融，值得读；但偏推理加速而非 … |
| 2026-10-21 | 8.2 | — | Agent Runtime & Sandbox · ACM SIGOPS ATC 2026 | [gKSM: GPU Memory Deduplication at Driver Layer for Serverless LLM Inference](https://arxiv.org/abs/2610.25219) · [详情](2610.25219.md) | 机制具体、有真实 GPU 测量，是少见的 GPU 侧 KSM 系统工作，值得精读。 |
