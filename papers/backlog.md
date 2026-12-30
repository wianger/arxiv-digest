# 备选清单

> 全文分达标、但还没推上的论文，共 **305** 篇，每天和新论文一起重新比较；各板块按最近一次比较的名次排列。

## AI Infra（199 篇）

| 分数 | 论文 | 一句话 | 达标日期 |
|---|---|---|---|
| 8.58 | [SALT: Fail-Fast Session Admission for Prefix-Cached LLM Serving under Overload](https://arxiv.org/abs/2612.11196) | 值得读：机制清晰、真实 GPU 测量充分，是会话级准入控制与亚稳态分析的扎实系统工作。 | 2026-12-23 |
| 8.85 | [Knock! Knock! Nobody Home: KV Pages Evicted for Good, Revealing Only Length](https://arxiv.org/abs/2612.43371) | 值得精读：机制证明清晰、vLLM 真实测量扎实，页计数侧信道分析是额外亮点。 | 2026-12-30 |
| 9.0 | [ModelOS: Elevating Large Models to First-Class OS Abstractions](https://arxiv.org/abs/2612.35986) | 值得精读：机制清晰、真实硬件测量充分，是推理系统与 OS/GPU 栈交叉的强参考 | 2026-12-23 |
| 9.0 | [SamePath: Full-Stack Deterministic LLM Inference Across GPU Generations and Vendors](https://arxiv.org/abs/2612.11575) | 值得精读：机制清晰、跨厂商 bit-exact 是硬结果，吞吐代价与失败分析都讲透。 | 2026-12-23 |
| 8.7 | [Strata: Hierarchical Context Caching for Long Context Language Model Serving](https://www.usenix.org/conference/osdi26/presentation/xie-zhiqiang) · OSDI 2026 | 值得精读：机制清晰、真实硬件测量充分，是长上下文KV分层缓存与调度设计的强参考 | 2026-12-27 |
| 8.3 | [Simple Is Better: Multiplication May Be All You Need for LLM Request Scheduling](https://www.usenix.org/conference/osdi26/presentation/zhang-dingyan) · OSDI 2026 | 值得读：机制极简但分析扎实，有真实集群与生产数据，是调度器设计的可迁移范式。 | 2026-12-28 |
| 8.68 | [Libra: Flexible Request Partitioning and Scheduling for Serving Unbalanced and Dynamic LLM Workloads](https://www.usenix.org/conference/nsdi26/presentation/ruan-libra) · NSDI 2026 | 值得读：机制清晰、真实硬件测量充分，是 PD 调度方向可直接借鉴的系统设计。 | 2026-12-27 |
| 8.65 | [CONTINUUM: Restoring the Contiguous Tensor Abstraction Efficiently for Dynamic AI Workloads via Hardware Virtualization](https://proceedings.mlr.press/v306/zhang26iu.html) · ICML 2026 | 值得读：把GPU MMU虚拟化做成微秒级运行时原语，机制清晰、有真实硬件数据，对serving内存管理有直接借鉴价值。 | 2026-12-27 |
| 8.1 | [Routing the Speculation: Expert-Activation Footprint as a Missing Dimension in MoE Speculative Decoding](https://arxiv.org/abs/2612.32635) | 值得读：机制清晰、有生产栈真实测量与跨模型验证，是MoE speculative serving代价建模的直接可复用修正 | 2026-12-22 |
| 8.85 | [Rearchitecting the KV Cache for On-CPU LLM Serving](https://arxiv.org/abs/2612.12029) | 值得精读：机制具体、真实 AMX 硬件测量充分、消融完整，是 CPU 推理 KV 管理的可迁移设计 | 2026-12-23 |
| 9.05 | [The 2KB Token: Attending Directly to a Shared Cross-Layer KV Cache](https://arxiv.org/abs/2612.40502) | 值得精读：机制清晰、真实硬件测量充分，是KV cache压缩与decode kernel结合的强系统工作 | 2026-12-25 |
| 8.1 | [TriShard: Breaking the KV Capacity Wall in Context Parallelism for Long-Context LLM Serving](https://arxiv.org/abs/2612.26616) | 值得读：机制清晰、生产集群实测充分，是 CP 长上下文 serving 容量墙的系统级解法，但 PP 端到端与 256K+ 重叠边界仍是空白 | 2026-12-17 |
| 8.6 | [Towards High-Goodput LLM Serving with Prefill-decode Multiplexing](https://doi.org/10.1145/3779212.3790236) · ASPLOS 2026 | 值得读：机制清晰、真实硬件测量充分，是PD复用方向少见的完整系统实现 | 2026-12-28 |
| 8.65 | [Seer: Online Context Learning for Fast Synchronous LLM Reinforcement Learning](https://www.usenix.org/conference/osdi26/presentation/qin) · OSDI 2026 | 值得精读：机制清晰、真实大规模测量充分，是同步 RL rollout 长尾优化的强参考 | 2026-12-27 |
| 8.55 | [Event Tensor: A Unified Abstraction for Compiling Dynamic Megakernel](https://mlsys.org/2026/papers/46ef4a0a-9d6a-5a42-acc4-808b04aec6c2) · MLSys 2026 | 值得读：机制清晰、真实 B200 测量充分，且 AOT 消除 CUDA Graph 重捕获对生产 serving 有直接价值。 | 2026-12-24 |
| 8.65 | [ShadowSched: Optimizing LLM Scheduling Continually with In-Production Shadow Simulation](https://arxiv.org/abs/2612.14428) | 值得读：生产级影子仿真+快速校准仿真器的系统机制清晰，有真实千卡集群测量与失败分析。 | 2026-12-23 |
| 8.85 | [Sillage: Fast Serving of Block-Diffusion Mixture-of-Experts Language Models](https://arxiv.org/abs/2612.10463) | 值得精读：机制清晰、真实硬件测量充分，是dLLM+MoE服务系统的强参考实现。 | 2026-12-23 |
| 8.78 | [RSI-Scale: Evolving Agentic Data Synthesis Systems at Scale in Minutes](https://arxiv.org/abs/2612.40527) | 值得精读：机制清晰、真实集群测量扎实，是集群级RSI调度的可复现范本 | 2026-12-25 |
| 8.48 | [SDCs in the Wild: Characterizing and Diagnosing SDC-Defective GPUs in Production LLM Training (Operational Systems)](https://www.usenix.org/conference/osdi26/presentation/zheng) · OSDI 2026 | 值得读：真实生产故障表征 + 可落地的确定性重放诊断机制，对大规模训练可靠性系统有直接借鉴价值 | 2026-12-28 |
| 8.55 | [SwiftEP: Accelerating MoE Inference with Buffer Fusion and TMA Offloading](https://www.usenix.org/conference/nsdi26/presentation/li-xingyi) · NSDI 2026 | 值得读：机制清晰、真实集群消融完整，是 MoE 通信库优化的高价值参考。 | 2026-12-24 |
| 8.58 | [TileLang: Bridge Programmability and Performance in Modern Neural Kernels](https://proceedings.iclr.cc/paper_files/paper/2026/hash/76fb92288bf90360c527efb0d1c2aba6-Abstract-Conference.html) · ICLR 2026 | 值得读：机制（FTG+布局/流水线推断）讲得清楚，双GPU真实测量充分，是kernel编译器方向的高质量参考。 | 2026-12-25 |
| 8.85 | [Moodist: GPU Collectives as CPU-Driven Compiled Plans](https://arxiv.org/abs/2612.45769) | 值得精读：机制清晰、真实硬件测量充分、开源可复现，是通信系统设计的强参考。 | 2026-12-30 |
| 8.45 | [Beluga: A CXL-Based Memory Architecture for Scalable and Efficient LLM KVCache Management](https://doi.org/10.1145/3786627) · SIGMOD 2026 | 值得读：首个商用CXL 2.0交换机GPU集群实测，机制与数字扎实，可直接迁移到KV卸载系统设计 | 2026-12-24 |
| 8.65 | [Attack of the Bubbles: Straggler-Resilient Pipeline Parallelism for Large Model Training](https://www.usenix.org/conference/nsdi26/presentation/wu-tianyuan) · NSDI 2026 | 机制清晰、真实集群测量扎实，是分布式训练容错方向值得精读的系统论文。 | 2026-12-27 |
| 8.3 | [Shift Parallelism: Low-Latency, High-Throughput LLM Inference for Dynamic Workloads](https://doi.org/10.1145/3779212.3790219) · ASPLOS 2026 | 机制清晰、真实硬件与生产trace测量充分且开源，值得精读 | 2026-12-29 |
| 8.48 | [Unleashing Scalable Context Parallelism for Foundation Models Pre-Training via FCP](https://mlsys.org/2026/papers/37df5158-dc2c-5ecc-8283-1acf173ad54c) · MLSys 2026 | 机制清晰、真实集群测量充分，是长上下文训练CP调度值得精读的一篇。 | 2026-12-28 |
| 8.48 | [Syncopate: Efficient Multi-GPU AI Kernels via Automatic Chunk-Centric Compute-Communication Overlap](https://www.usenix.org/conference/osdi26/presentation/qiang) · OSDI 2026 | 值得读：机制清晰、真实 H100 测量充分、开源可复现，是细粒度重叠编译的扎实工作。 | 2026-12-23 |
| 8.85 | [AgentENV: Scaling Execution Environments for AI Agents](https://arxiv.org/abs/2612.35218) | 值得精读：机制清晰、真实硬件与生产负载测量充分，是agent沙箱状态弹性的标杆系统工作 | 2026-12-23 |
| 8.65 | [TrainMover: An Interruption-Resilient Runtime for ML Training](https://www.usenix.org/conference/osdi26/presentation/lao) · OSDI 2026 | 值得读：机制清晰、真实千卡测量、开源，是训练容错与 CCL 动态成员管理的强参考 | 2026-12-27 |
| 8.85 | [StateCake: Compiling Versioned Recurrent State for Branched LLM Inference](https://arxiv.org/abs/2612.14411) | 值得精读：机制清晰、真实GPU测量充分、可复现性强，是分支推理状态管理的扎实系统工作。 | 2026-12-23 |
| 8.55 | [Rill: Reclaiming Memory from Live Agent MicroVMs](https://arxiv.org/abs/2612.40713) | 值得读：机制层次清晰、真机大规模测量扎实，是agent沙箱内存管理的强参考，但需注意不等预算对比与WebArena无收益的负面结果。 | 2026-12-25 |
| 8.7 | [DModel: Scheduling Communication-Computation Overlap for Hybrid-Parallel Foundation Model Training](https://arxiv.org/abs/2612.15224) | 值得读：机制具体、真实千卡测量充分，是MoE训练通信重叠与长上下文系统的实用参考。 | 2026-12-23 |
| 8.58 | [Tessera: A Holistic Pipeline Parallelism Framework for Trillion-Parameter Heterogeneous MoE Training (Operational Systems)](https://www.usenix.org/conference/osdi26/presentation/hu-weifang) · OSDI 2026 | 值得读：机制清晰、生产级真实测量充分，是异构MoE流水线重叠的强参考 | 2026-12-24 |
| 8.55 | [Efficient Long-Context Language Model Training by Core Attention Disaggregation](https://mlsys.org/2026/papers/74c05bf1-4d6f-55d1-8550-ea0030a2edfa) · MLSys 2026 | 值得读：机制清晰、真实大规模测量充分，是长上下文训练负载均衡的可迁移设计 | 2026-12-27 |
| 8.55 | [Fast State Restoration in LLM Serving with HCache](https://doi.org/10.1145/3689031.3696072) · EuroSys 2025 | 值得精读：机制清晰、真实硬件测量充分，是 KV cache 恢复路径上少见的可迁移设计 | 2026-12-28 |
| 8.65 | [MonoKV: A SuperPOD-Native Unified KVCache Pool for Efficient LLM Serving](https://arxiv.org/abs/2612.31925) | 值得读：机制清晰、真实硬件测量充分，是SuperPOD/CXL类统一KV池的可迁移设计范本 | 2026-12-22 |
| 8.7 | [SpliceServe: Making Position-Independent KV Caching Pay Off for Concurrent Reasoning](https://arxiv.org/abs/2612.45125) | 值得读：机制清晰、真实硬件测量充分，是并发 PIC 服务系统设计的强参考 | 2026-12-30 |
| 8.58 | [SP-ECO: Zero-Overhead Online Tile Planning for Expert-Parallel MoE Decoding](https://arxiv.org/abs/2612.16465) | 值得读：机制清晰、真实集群与生产 trace 测量充分，是 MoE 解码调度与 kernel 协同的扎实系统工作 | 2026-12-23 |
| 8.55 | [PanPipe: Generalized Sequence Pipeline Parallelism across Attention Mechanisms for Long-Context LLM Training](https://arxiv.org/abs/2612.40826) | 机制清晰、真实硬件大规模测量充分，长上下文训练系统方向值得精读 | 2026-12-25 |
| 8.85 | [Certunda: Certified Rounding for Bit-Identical LLM Inference Across Independent Implementations](https://arxiv.org/abs/2612.12468) | 值得读：机制清晰、跨厂商真实硬件验证充分，是数值一致性与可验证推理的重要系统工作 | 2026-12-23 |
| 8.45 | [Shallow-Recompute, Deep-Offload: The Telescoping Value Law and Contiguous Split Architecture for Multi-Tier LLM Prefix Caching](https://arxiv.org/abs/2612.43473) | 值得读：机制清晰、理论+生产trace+真实硬件三层验证，对KV分层卸载设计有直接借鉴 | 2026-12-30 |
| 8.85 | [TensorBridge: Bridging Microscaled FP4 Weights to FP8 Tensor Cores for LLM Serving](https://arxiv.org/abs/2612.39491) | 值得读：机制清晰、真实 H100 测量充分、开源可复现，是低比特推理 kernel 设计的优秀范例 | 2026-12-24 |
| 8.63 | [The Convexity Law of Prefix Caching: The Price of Prefix-Closure, Throughput-Tail-Latency Tradeoffs, and Competitive Eviction](https://arxiv.org/abs/2612.43476) | 值得读：理论紧界+可落地驱逐机制+真实trace与GPU验证，对KV缓存系统设计有直接借鉴 | 2026-12-30 |
| 8.55 | [PanoSpec: Draft-as-Prior for Communication-Efficient Speculative Decoding with KV Cache Offloading](https://arxiv.org/abs/2612.42594) | 值得读：机制清晰可迁移，真实硬件测量充分，且逐位无损保证使结论可信。 | 2026-12-29 |
| 8.85 | [FacetMoE: Rethinking MoE Training for Fine-Grained Experts](https://arxiv.org/abs/2612.12992) | 值得精读：机制清晰、真实多卡训练测量充分，是细粒度MoE训练系统的强参考 | 2026-12-23 |
| 8.3 | [Asynchronous RL Done Right: Balance the Nodes Before Bounding Staleness](https://arxiv.org/abs/2612.39594) | 值得读：机制清晰、真实硬件大规模测量充分，对做 RL 训练系统的人有直接可用的配置流程与诊断信号。 | 2026-12-24 |
| 8.85 | [CoRoll: Fast and Memory-Efficient Mixed-Version Rollout for Asynchronous RL Post-Training](https://arxiv.org/abs/2612.16393) | 值得精读：机制清晰、真实硬件测量充分，稀疏权重链+融合decode kernel的设计可直接迁移到RL训练系统与多版本推理。 | 2026-12-23 |
| 8.65 | [veScale-FSDP: Flexible and High-Performance FSDP at Scale](https://mlsys.org/2026/papers/0931dd22-134c-5303-914c-2e3a33e8b996) · MLSys 2026 | 值得读：机制清晰、真实大规模测量充分，是 FSDP 通信与显存优化的可复现参考 | 2026-12-24 |
| 8.48 | [Understanding and Preventing KV Capacity Driven Metastability in Agentic LLM Serving](https://arxiv.org/abs/2612.38927) | 值得读：机制清晰、有真实硬件与生产trace验证，metastability刻画对agentic serving系统设计有直接启发。 | 2026-12-24 |
| 8.65 | [Good Readers Can Be Poor Writers: KV Cache Reuse in Looped Language Models](https://arxiv.org/abs/2612.41143) | 值得读：机制清晰、理论可迁移、vLLM真实测量充分，是KV缓存共享与多深度服务的直接参考。 | 2026-12-25 |
| 8.55 | [Tree-MSA: Eliminating Prefix Recomputation in Production-Scale Agent RL with MiniMax Sparse Attention](https://arxiv.org/abs/2612.16864) | 值得读：机制清晰、真实生产规模测量充分，是前缀共享训练与稀疏注意力CP结合的完整系统方案 | 2026-12-23 |
| 8.78 | [TokenWeave: Efficient Compute-Communication Overlap for Distributed LLM Inference](https://mlsys.org/2026/papers/4f16824a-7e2f-5365-82ec-a715188ec3d7) · MLSys 2026 | 值得精读：机制具体、真实H100/B200测量充分、已集成vLLM并开源，是TP推理通信重叠的实用方案。 | 2026-12-23 |
| 8.65 | [MoE-Suika: Reusing Quantized Draft Weights for Lossless MoE Expert Offloading](https://arxiv.org/abs/2612.32217) | 值得读：机制清晰、真实硬件测量充分、有可复现的逐比特校验与双布局取舍分析，是MoE卸载与压缩交叉的扎实系统工作。 | 2026-12-22 |
| 8.8 | [Sluice: Scheduling Host Memory for KV-Cache Reloads on Multi-GPU Nodes](https://arxiv.org/abs/2612.36934) | 值得读：机制清晰、真实硬件测量扎实，是KV卸载与NUMA内存调度的可复现系统工作 | 2026-12-23 |
| 8.85 | [Authorizing Agent Tool Calls on Clean Model State](https://arxiv.org/abs/2612.15274) | 值得读：机制清晰、跨三引擎可复现、有真实 GPU 测量与形式化验证，是 agent 安全与 serving 系统交叉的扎实工作。 | 2026-12-23 |
| 8.85 | [Rethinking Process Snapshots for Near-Warm Serverless Cold Starts](https://www.usenix.org/conference/osdi26/presentation/holmes) · OSDI 2026 | 值得精读：OS原语级机制清晰、真实硬件测量充分、开源可复现，是冷启动与快照恢复方向的标杆工作。 | 2026-12-24 |
| 8.48 | [MTraining: Distributed Dynamic Sparse Attention for Efficient Ultra-Long Context Training](https://mlsys.org/2026/papers/85dfeb8e-c160-5ae1-924a-324bb86aba95) · MLSys 2026 | 值得读：机制清晰、真实集群测量充分，是分布式稀疏注意力训练的系统级参考 | 2026-12-29 |
| 8.85 | [HipKittens: Fast and Furious AMD Kernels](https://mlsys.org/2026/papers/73f96e9e-4661-5357-ad6b-bc8dbeef4a16) · MLSys 2026 | 值得精读：机制具体、真实硬件测量充分，是AMD kernel编程与调度原则的系统性参考 | 2026-12-26 |
| 8.55 | [Beyond Token Balance: Chasing the Drifting Optimum of Expert Placement in MoE Serving](https://arxiv.org/abs/2612.37069) | 值得读：机制清晰、真实硬件测量充分，且开源，是 MoE 推理放置与运行时调度的扎实系统工作。 | 2026-12-23 |
| 8.7 | [CacheSplice: An Efficient Self-Speculative System for Long-Context Large Language Model Inference](https://arxiv.org/abs/2612.45583) | 值得精读：机制清晰、真实硬件测量充分，是长上下文 KV 管理与自投机解码结合的可复现系统设计 | 2026-12-30 |
| 8.3 | [Co-Optimizing Compute and Network for Fast KV Cache Migration Across LLM Agents](https://arxiv.org/abs/2612.34363) | 值得读：机制清晰、真实硬件测量充分，sender侧投影+质量门控联合规划可直接迁移到跨模型KV复用系统 | 2026-12-23 |
| 8.65 | [Mooring: Scaling AI Agent Sandboxing with Memory Tiering and Pooling over CXL](https://arxiv.org/abs/2612.21578) | 值得读：机制清晰、真实CXL硬件测量充分，是agent沙箱内存池化与轻量迁移的可复现系统设计。 | 2026-12-17 |
| 8.85 | [GPU Checkpoint/Restore Made Fast and Lightweight](https://www.usenix.org/conference/fast26/presentation/zeng) · FAST 2026 | 机制清晰、真实硬件测量充分、数字扎实，是GPU C/R方向值得精读的系统论文。 | 2026-12-25 |
| 8.48 | [ParallelKittens: Systematic and Practical Simplification of Multi-GPU AI Kernels](https://mlsys.org/2026/papers/66324bf5-be2e-5ede-8d6e-e356e5c8d255) · MLSys 2026 | 值得读：机制拆解清晰、真实硬件数据充分、代码开源，是构建多GPU kernel的实用参考 | 2026-12-26 |
| 8.3 | [APRO-MoE: Adaptive Precision Offloading for Efficient SSD-backed MoE Serving](https://arxiv.org/abs/2612.16084) | 值得读：机制清晰、真实硬件测量充分，是SSD-backed MoE推理的强参考实现。 | 2026-12-23 |
| 8.3 | [HACK: Homomorphic Acceleration via Compression of the Key-Value Cache for Disaggregated LLM Inference](https://doi.org/10.1145/3718958.3750481) · SIGCOMM 2025 | 值得读：机制具体、真实多GPU测量充分，是分离式推理KV压缩与低比特attention的扎实系统工作。 | 2026-12-28 |
| 8.6 | [SluiceKV: Coordinating KV Cache I/O and GPU Admission in LLM Serving](https://arxiv.org/abs/2612.39579) | 值得读：损失归因机制与 TP 协同早停设计清晰，真实硬件测量扎实，且诚实报告写放大与解码停顿代价。 | 2026-12-24 |
| 8.43 | [CGIO: Coexistence of CPU- and GPU-Initiated I/O on a Single NVMe Namespace](https://arxiv.org/abs/2612.42535) | 值得读：问题真实、机制清晰、真实硬件测量充分，是 GPU 直连存储与内核栈共存的可复现系统设计 | 2026-12-29 |
| 8.48 | [FlashUVM: Rethinking Unified Virtual Memory on CPU-GPU Superchips](https://arxiv.org/abs/2612.32038) | 值得读：机制清晰、GH200真实测量充分，是UVM卸载方向少见的系统级工作 | 2026-12-22 |
| 8.3 | [fabric-lib: RDMA Point-to-Point Communication for LLM Systems](https://mlsys.org/2026/papers/630a5d04-ef47-58c6-9584-667d0309a50d) · MLSys 2026 | 值得读：机制清晰、真实硬件测量充分，是跨云 RDMA 可移植性的实用系统工作 | 2026-12-26 |
| 8.48 | [Achieving Cloud-Grade SLOs for Local Mixture-of-Experts Inference through CPU–GPU Hybrid Design](https://www.usenix.org/conference/osdi26/presentation/wang-wenxin) · OSDI 2026 | 值得读：机制具体、真实硬件测量充分，是本地MoE异构推理系统设计的扎实参考 | 2026-12-27 |
| 8.1 | [TorchSpec: A Framework for Disaggregated Speculative Decode Training](https://arxiv.org/abs/2612.40677) | 值得读：真实前沿规模的生产测量与解耦机制清晰，是推理-训练协同系统的可复现参考 | 2026-12-25 |
| 8.3 | [PolarKV: Tier Locally, Serve Globally - A KV Cache over Cloud Memory and Storage](https://www.vldb.org/pvldb/vol19/p4480-chen.pdf) · VLDB 2026 | 值得读：云原生 KV cache 分层机制清晰，有同预算对比与真实线上数据，可迁移性强。 | 2026-12-28 |
| 8.55 | [TwinCore: Native-Exact Heterogeneous CPU-GPU Serving for Memory-Constrained MoE Models](https://arxiv.org/abs/2612.28716) | 值得读：机制具体、真实硬件测量充分，bit-exact参考与恢复空间界可迁移到其他异构推理系统 | 2026-12-18 |
| 8.7 | [BiTonic: Unlocking NVFP4 KV Cache for Long-Context LLM Decoding on FP8 Tensor Cores](https://arxiv.org/abs/2612.13790) | 值得读：机制讲得清楚、消融完整、真实 H100 与 vLLM 端到端数据齐全，是低比特 KV 解码的扎实系统工作。 | 2026-12-23 |
| 8.65 | [Life in the Fast Lane: Scaling Agent Sandboxes with Cross-Node Fan-Out](https://arxiv.org/abs/2612.14394) | 值得读：机制清晰、真实 CXL 硬件测量充分，是 agent 沙箱跨节点 fork 的可复现系统设计。 | 2026-12-23 |
| 8.1 | [Revisiting Pipeline Parallelism for LLM Serving](https://www.usenix.org/conference/osdi26/presentation/hwang) · OSDI 2026 | 值得读：机制清晰、真实硬件与trace测量充分，是PCIe/无NVLink场景下PP服务的实用调度方案 | 2026-12-28 |
| 8.55 | [RLBoost: Harvesting Preemptible Cloud Resources for Cost-Efficient Reinforcement Learning on LLMs](https://www.usenix.org/conference/nsdi26/presentation/wu-yongji) · NSDI 2026 | 值得读：机制具体、真实H100 spot trace测量充分，是RL训练系统与抢占式资源调度的可复现参考。 | 2026-12-28 |
| 8.45 | [Spec-MK: Fusing the Draft and Target Models of Speculative Decoding in One Persistent MegaKernel](https://arxiv.org/abs/2612.30452) | 值得读：机制具体、消融扎实、有真实B200测量，且给出候选链命中率边界这一可迁移insight | 2026-12-21 |
| 8.48 | [BubbleTune: Moving Agent Experience into Weights with Spare Serving Capacity](https://arxiv.org/abs/2612.21547) | 值得读：把agent经验内化做成serving系统闭环，机制与真实测量都扎实 | 2026-12-17 |
| 8.65 | [PlateauTree: Hardware-Tile-Aligned Draft-Tree Speculative Decoding on Ascend NPUs](https://arxiv.org/abs/2612.40521) | 值得读：机制具体、真实NPU测量充分，且负面结果与硬件边界刻画对做异构推理系统很有价值 | 2026-12-25 |
| 8.6 | [NDGuard: Detecting and Fixing LLM Inference Nondeterminism on Edge NPUs](https://arxiv.org/abs/2612.40881) | 值得读：机制定位扎实、实验预注册且覆盖多芯片多运行时，对端侧推理与 agent 运行时可靠性有直接借鉴价值。 | 2026-12-25 |
| 8.48 | [FastRSI Technical Report: Fast, Non-Intrusive Recursive Self-Improvement on Production Inference Engines](https://arxiv.org/abs/2612.45300) | 值得读：机制清晰、真实硬件测量充分，是推理引擎热更新与闭环优化基础设施的扎实参考 | 2026-12-30 |
| 8.1 | [RobustRL: Role-Based Fault Tolerance System for RL Post-Training](https://www.usenix.org/conference/osdi26/presentation/chen-zhenqian) · OSDI 2026 | 值得读：机制清晰、真实集群测量充分，是RL训练容错少有的系统级工作 | 2026-12-25 |
| 8.65 | [MappedAttention: Grouping Similar Keys into Virtual Pages for Sparse Attention](https://arxiv.org/abs/2612.30315) | 值得读：机制清晰、真实vLLM测量充分、免训练免校准，是稀疏注意力router加速的可复现设计。 | 2026-12-21 |
| 8.55 | [FlexLLM: Token-Level Co-Serving of LLM Inference and Finetuning with SLO Guarantees](https://www.usenix.org/conference/nsdi26/presentation/oliaro) · NSDI 2026 | 机制清晰、真实硬件测量充分，是推理服务与训练共置方向值得精读的系统论文 | 2026-12-24 |
| 8.1 | [BOLT-KV: Rethinking KV Movement in Confidential LLM Serving](https://arxiv.org/abs/2612.22447) | 值得读：机制刻画清晰、真实 CC 硬件测量扎实，对 KV 分层与机密推理系统有直接借鉴价值。 | 2026-12-17 |
| 8.1 | [TraCT: Disaggregated LLM Serving with CXL Shared Memory KV Cache at Rack Scale](https://arxiv.org/abs/2612.13607) | 值得读：CXL共享内存替代RDMA做KV cache传输的完整软件栈机制与真实硬件数据都到位 | 2026-12-23 |
| 8.48 | [DIC: Decoupling GPU-Initiated Communication from RNIC Control Interfaces](https://arxiv.org/abs/2612.28874) | 值得读：把 GPU 发起通信的接口边界从 RNIC 私有格式解耦，机制清晰且有真实 FPGA RNIC 与 16 GPU 测量。 | 2026-12-18 |
| 8.85 | [MGraph: A Multi-Level Graph-Based System for Observing, Diagnosing, and Simulating Large-Scale LLM Training](https://arxiv.org/abs/2612.11421) | 强烈值得读：机制清晰、生产级真实测量、可迁移的依赖图+时序模型设计，是训练系统可观测性方向的标杆工作 | 2026-12-23 |
| 8.85 | [Linear Indexer: Understanding and Accelerating DeepSeek Sparse Attention](https://arxiv.org/abs/2612.38694) · ICLR 2027 | 值得读：机制清晰、训练无关、真实H20端到端测量充分，是长上下文稀疏注意力索引器的实用加速。 | 2026-12-24 |
| 8.1 | [Revisiting Parameter Server in LLM Post-Training](https://proceedings.iclr.cc/paper_files/paper/2026/hash/e372bfe389adbf742a759396f0170356-Abstract-Conference.html) · ICLR 2026 | 值得读：机制清晰、真实A100测量充分、开源可复现，适合做训练系统的人借鉴通信解耦思路。 | 2026-12-27 |
| 8.3 | [Magnet: Cache-Aware Push&Pull Scheduling for Serverless Inference Services](https://arxiv.org/abs/2612.39965) | 值得读：机制清晰、真实硬件测量充分，KV 块级亲和与 pull 调度可直接借鉴到 LLM serving 路由设计 | 2026-12-25 |
| 9.1 | [Unifying Mixed-Precision KV Cache Policies for LLM Serving with Allotrope](https://arxiv.org/abs/2612.14202) | 值得精读：机制清晰、双引擎双GPU实测充分，是KV cache系统设计的可复用范式 | 2026-12-23 |
| 8.85 | [UCCL-Tran: An Extensible Software Transport Layer for GPU Networking](https://www.usenix.org/conference/osdi26/presentation/zhou-yang) · OSDI 2026 | 值得精读：机制清晰、真实多厂商硬件测量充分，是GPU网络可扩展传输层的强参考实现 | 2026-12-28 |
| 8.65 | [Flashlight: PyTorch Compiler Extensions to Accelerate Attention Variants](https://mlsys.org/2026/papers/7580aba3-f630-5e69-a549-045728dd77a9) · MLSys 2026 | 值得读：编译器原生融合attention的机制清晰、可迁移，且有真实GPU与端到端测量。 | 2026-12-28 |
| 8.0 | [Efficient LLM Serving on Commodity GPU Clusters with Data-Reduced Cross-Instance Orchestration](https://www.usenix.org/conference/osdi26/presentation/du) · OSDI 2026 | 值得读：面向商品化集群的务实 serving 设计，机制清晰、真实集群测量充分，可直接借鉴其时间分离与循环激活思路。 | 2026-12-25 |
| 8.3 | [Di-PS: System-Algorithm Co-Design for Asynchronous and Heterogeneous Cross-cluster LLM Training at Scale](https://www.usenix.org/conference/nsdi26/presentation/li-shengwei) · NSDI 2026 | 值得读：机制清晰、有真实万卡级生产测量与故障统计，是跨集群训练系统的强参考 | 2026-12-28 |
| 8.1 | [Agentix: An Efficient Serving Engine for LLM Agents as General Programs](https://www.usenix.org/conference/nsdi26/presentation/luo) · NSDI 2026 | 值得读：把 OS 调度思想落到程序级 LLM serving，机制清晰、真实 GPU 测量充分，可直接借鉴到自己的 serving 调度研究。 | 2026-12-27 |
| 8.58 | [Tandem: Keeping Every Agent Program Fast with Program-Aware KV Reuse](https://arxiv.org/abs/2612.14344) | 值得读：机制清晰、真实H100/A100测量充分，是agent serving调度与KV管理的可复现参考 | 2026-12-23 |
| 8.1 | [HeteCCL: Synthesizing Near-Optimal Collective Communication Schedules for Heterogeneous GPU Clusters](https://www.usenix.org/conference/nsdi26/presentation/hei) · NSDI 2026 | 值得读：异构集合通信调度合成问题讲得清楚，机制可落地，有真实多代 GPU 测量与端到端训练数据。 | 2026-12-24 |
| 8.45 | [Composable Performance Modeling for Coupled Program Transformation and Kernel Scheduling on Multi-Engine NPUs](https://arxiv.org/abs/2612.32631) · HPCA 2027 | 值得读：机制清晰、真实三平台测量充分，是NPU编译与调度耦合的可复现系统工作 | 2026-12-22 |
| 8.1 | [WarmServe: Enabling One-for-Many GPU Prewarming for Multi-LLM Serving](https://proceedings.mlr.press/v306/lou26f.html) · ICML 2026 | 值得读：机制清晰、有真实 GPU 测量与消融，是推理系统预暖与显存管理的可复现参考 | 2026-12-26 |
| 8.3 | [RollArt: Disaggregated Multi-Task Agentic RL Training at Scale](https://www.usenix.org/conference/osdi26/presentation/gao) · OSDI 2026 | 值得读：机制清晰、真实异构集群与生产规模测量充分，是agentic RL训练系统的强参考 | 2026-12-24 |
| 8.6 | [FastServe: Iteration-Level Preemptive Scheduling for Large Language Model Inference](https://www.usenix.org/conference/nsdi26/presentation/wu-bingyang) · NSDI 2026 | 值得读：机制清晰、真实硬件测量充分，是 LLM serving 抢占调度的代表性系统工作。 | 2026-12-29 |
| 8.45 | [Efficient Serving of LLM Agents on MoE Models](https://arxiv.org/abs/2612.44757) | 值得读：机制清晰、真实硬件测量充分，slice抽象与RA disaggregation可直接迁移到MoE serving系统设计 | 2026-12-30 |
| 8.25 | [SYMI: Efficient Mixture-of-Experts Training via Model and Optimizer State Decoupling](https://www.usenix.org/conference/nsdi26/presentation/skiadopoulos) · NSDI 2026 | 机制清晰、零迁移重平衡的insight可迁移，值得读；但实验规模偏小，需关注大集群与长训练下的可扩展性。 | 2026-12-27 |
| 8.55 | [SnapWeave: Cross-Snapshot Page Sharing for Agent Sandboxes](https://arxiv.org/abs/2612.30388) | 机制清晰、真实系统测量扎实，是agent沙箱快照内存共享的强系统论文，值得精读 | 2026-12-21 |
| 8.48 | [NuXS: Efficient Execution of Adaptive-Compute MoEs](https://arxiv.org/abs/2612.27681) | 值得读：机制清晰、真实硬件测量充分，是 MoE 自适应计算落地的系统级参考。 | 2026-12-18 |
| 8.48 | [DITRON: Distributed Multi-level Tiling Compiler for Parallel Tensor Programs](https://proceedings.mlr.press/v306/zheng26ai.html) · ICML 2026 | 值得读：机制清晰、真实集群测量充分，是分布式 kernel 编译器的强参考实现。 | 2026-12-28 |
| 8.3 | [From Tokens to Layers: Redefining Stall-Free Scheduling for MoE Serving with Layered Prefill](https://mlsys.org/2026/papers/1dd604df-ab33-501f-b218-c0955f22bf86) · MLSys 2026 | 值得读：机制简单但切中 MoE 服务真实瓶颈，有完整真实硬件测量与能耗数据，可直接借鉴到调度器设计。 | 2026-12-26 |
| 8.25 | [DroidSpeak: KV Cache Sharing Across Fine-tuned Model Variants](https://www.usenix.org/conference/nsdi26/presentation/liu-yuhan) · NSDI 2026 | 值得读：罕见地给出跨模型 KV 共享的层敏感度实证与可落地系统机制，数字扎实。 | 2026-12-24 |
| 8.55 | [FlashFuser: Expanding the Scale of Kernel Fusion for Compute-Intensive Operators via Inter-Core Connection](https://doi.org/10.1109/hpca68181.2026.11408495) · HPCA 2026 | 值得读：DSM 融合的机制、剪枝规则与真实 H100 测量都讲得清楚，可直接借鉴到自己的融合编译器。 | 2026-12-23 |
| 8.85 | [AgentsOS: A Bare-Metal Rust OS Kernel for Multi-Agent Systems](https://arxiv.org/abs/2612.15688) | 值得读：机制清晰、真实硬件测量充分，是 agent 原生 OS 抽象的重要参考，但需注意其单用户信任模型与原型局限。 | 2026-12-23 |
| 8.58 | [EmbedKV: Scalable KV Cache Compression via Embedded Transform Coding](https://arxiv.org/abs/2612.30841) | 值得读：机制清晰、真实GPU码流与TTFT测量扎实，是KV cache传输编码的强参考 | 2026-12-21 |
| 8.3 | [Revisiting Execution and Persistence Granularity for Hybrid LLM Prefill](https://arxiv.org/abs/2612.44169) | 值得读：机制清晰、真实硬件测量充分、消融分解到位，是混合模型serving状态管理的实用设计 | 2026-12-30 |
| 8.58 | [Multi-LoRA Training: Synchronization Is All Devices Don't Need](https://arxiv.org/abs/2612.15016) | 值得精读：机制清晰、真实硬件测量充分，是异步多LoRA训练系统的强参考 | 2026-12-23 |
| 8.3 | [KVStripe: Load-Balanced Execution of Decode Attention in LLM Serving](https://arxiv.org/abs/2612.20395) | 值得读：机制清晰、三平台真实replay与固定plan消融扎实，realization成本这一insight可迁移 | 2026-12-17 |
| 8.65 | [PipeThreader: Software-Defined Pipelining for Efficient DNN Execution](https://www.usenix.org/conference/osdi25/presentation/cheng) · OSDI 2025 | 值得读：机制清晰、双平台真实测量、开源在 TileLang，是 tile 级软件流水调度的扎实系统工作。 | 2026-12-28 |
| 8.48 | [ToolKV: Turning Tool Waits into Scheduling Opportunities for Programmatic Tool-Calling Agents](https://arxiv.org/abs/2612.27994) | 值得读：机制清晰、真实硬件测量充分，KV放置与恢复重叠设计可直接迁移到agent serving系统。 | 2026-12-18 |
| 8.1 | [Godwit: Burning Model Weights for KV Cache During a Single Generation](https://arxiv.org/abs/2612.40182) | 值得读：机制具体、内存分配器层面的两个要求很实用，预注册实验扎实，但依赖嵌套模型与Gemma 3n特例。 | 2026-12-25 |
| 8.1 | [Keys Before Queries: Predicting Key Importance for Long-Context LLM Inference](https://arxiv.org/abs/2612.40067) | 值得读：把key选择移出关键路径的预取机制清晰，有真实H100吞吐与多模型loss数据，可迁移到KV卸载系统。 | 2026-12-25 |
| 8.53 | [PD-Flow: Turning Parallel Dataflows into Kernel Holobionts for Unified Multimodal Model Training](https://arxiv.org/abs/2612.10676) | 机制清晰、真实 H100 端到端测量充分，是值得精读的 kernel 并发调度系统工作。 | 2026-12-23 |
| 8.48 | [Infmem: Unified and Adaptive Memory Management for LLM Inference](https://arxiv.org/abs/2612.32023) | 值得读：机制具体、双GPU真实测量、vLLM可复现集成，是KV/权重统一弹性内存管理的扎实系统工作。 | 2026-12-22 |
| 8.58 | [Kanon: Infrastructure-Level Recursive Self-Improvement for LLM Accelerator Kernels](https://arxiv.org/abs/2612.41831) | 值得读：机制（流水线归因+门控搜索+带guard知识迁移）讲得清楚，三款真实NPU与端到端数据扎实，可迁移到其他加速器kernel优化。 | 2026-12-29 |
| 8.3 | [H-OPT: Drafting Beyond Verification for Expert Caching in MoE Inference](https://arxiv.org/abs/2612.35846) | 值得读：机制清晰可迁移，真实硬件端到端数据扎实，展示草稿预测与验证解耦这一反直觉但有效的设计 | 2026-12-23 |
| 8.8 | [vCheck: Formally Verified Checkpointing for LLM Training](https://arxiv.org/abs/2612.15803) | 值得读：机制清晰、真实硬件测量充分，且验证方法本身可迁移到其他并发系统 | 2026-12-23 |
| 8.78 | [KV-Kashin: Codebook-Free Two-Bit KV-Cache Compression](https://arxiv.org/abs/2612.44913) | 值得读：机制清晰、真实H200服务测量完整，是两比特KV压缩的可复现系统方案 | 2026-12-30 |
| 8.55 | [VTC: DNN Compilation with Virtual Tensors for Data Movement Elimination](https://www.usenix.org/conference/osdi26/presentation/hu-muyan) · OSDI 2026 | 值得读：机制清晰、真实GPU测量充分，对LLM解码阶段数据搬运消除有直接可借鉴的设计。 | 2026-12-24 |
| 8.1 | [No Buffer, No Bottleneck: Efficient Zero-Copy KV Cache Offloading for Long-Context LLMs](https://www.usenix.org/conference/osdi26/presentation/luo) · OSDI 2026 | 值得读：机制清晰、有真实 GH200 测量与消融，是零拷贝 KV 卸载少见的系统化实现，但收益受限于 NVLink-C2C 带宽。 | 2026-12-27 |
| 8.75 | [KCert: A Verified Optimizing Compiler for GPU Kernels](https://arxiv.org/abs/2612.18795) | 值得读：把验证编译扩展到并发 GPU kernel 的完整机制与真实硬件数据，对 kernel 生成与编译器方向有直接借鉴价值。 | 2026-12-23 |
| 8.3 | [GPU-Initiated CPU Expert Offload on Intel GPUs: Device-Side Hand-off Pitfalls and the Exposed CPU Step](https://arxiv.org/abs/2612.10247) | 值得读：罕见的负面结果与硬件可见性实测，机制和数字都扎实，但单平台单模型且依赖未声明行为 | 2026-12-23 |
| 8.65 | [InvisiViT: Disaggregated VLM Pretraining at Near-LLM Speed](https://arxiv.org/abs/2612.41953) | 值得读：机制清晰、真实大规模测量充分，是分离式多模态训练调度的可复现参考 | 2026-12-29 |
| 8.85 | [Skipped Tokens Are Not a Random Sample: A One-Token Correction for Sparse Attention](https://arxiv.org/abs/2612.38347) | 机制干净、公式闭式、实验扎实且开源，是稀疏注意力推理系统值得精读的一篇。 | 2026-12-24 |
| 8.43 | [DynAI: Coupled Dynamic Behavior Synthesis for Frontier LLM System Simulation](https://arxiv.org/abs/2612.38243) | 值得读：机制具体、真实硬件测量充分，且揭示了SpecDec在分层内存下反成负收益等可迁移insight | 2026-12-24 |
| 8.65 | [Locating the Errors That Matter in a Quantized KV Cache](https://arxiv.org/abs/2612.38796) | 值得读：机制洞察清晰、真实 vLLM 测量扎实，且给出可复现的 page stride 解耦设计。 | 2026-12-24 |
| 8.1 | [S-GAP: Saliency-Stratified Group Alignment via Permutations for Efficient LLM Prefill with N:M Activation Sparsity](https://arxiv.org/abs/2612.42805) | 机制清晰、有真实硬件加速与完整消融，值得读；注意仅2:4有实测加速且开销未拆分。 | 2026-12-29 |
| 8.4 | [Lodger: Cutting the Memory Management Overhead of Shared Virtual Addressing](https://arxiv.org/abs/2612.14113) | 值得读：根因分析清晰、机制具体、真实硬件测量充分，是SVA内存管理开销的扎实系统工作。 | 2026-12-23 |
| 8.23 | [Umap: Revisiting Memory-Mapped I/O on Distributed File Systems for Efficient Matrix Access (Operational Systems)](https://www.usenix.org/conference/osdi26/presentation/he-yongchao) · OSDI 2026 | 值得读：机制清晰、真实集群与生产数据扎实，是解耦存储下 mmap 路径重构的可借鉴范本。 | 2026-12-29 |
| 8.6 | [ZeroLattice: Running a 95B Language Model at 2M Context on a Single 32 GB RTX 5090](https://arxiv.org/abs/2612.47041) | 值得读：机制具体、真实硬件测量充分、消融清晰，是单卡大模型推理系统的可复现工程范本。 | 2026-12-30 |
| 8.45 | [Cov-EPLB: Covariance-Aware Expert Parallel Load Balancing](https://arxiv.org/abs/2612.28972) | 机制清晰、真实硬件验证且已进vLLM，但端到端增益仅1–5%，值得读机制而非追数字。 | 2026-12-18 |
| 8.1 | [Construct Before You Repair: Surrogate Contexts for Non-Prefix KV Cache Reuse](https://arxiv.org/abs/2612.32638) · ICLR 2027 | 机制朴素但洞察扎实、实验充分，值得读，尤其适合做KV复用与prefill优化的人 | 2026-12-22 |
| 8.29 | [Loop.xpu: Efficient Looped Language Model Inference on Heterogeneous Mobile SoCs](https://arxiv.org/abs/2612.32117) | 机制具体、真机测量扎实、消融完整，端侧异构推理方向值得精读 | 2026-12-22 |
| 8.6 | [Dusa: A Residency-Driven File System for CXL-SSDs](https://arxiv.org/abs/2612.39618) | 值得读：机制具体、真实 CMM-H 测量充分，Fidi 的软件驻留控制可迁移到其他硬件管理缓存设备。 | 2026-12-24 |
| 8.55 | [EDM: An Ultra-Low Latency Ethernet Fabric for Memory Disaggregation](https://doi.org/10.1145/3669940.3707221) · ASPLOS 2025 | 机制新颖且FPGA实测扎实，是内存解耦网络方向值得精读的系统工作。 | 2026-12-28 |
| 8.3 | [Joint Runtime Optimization of Expert Count and Precision for Efficient On-Device MoE Inference](https://arxiv.org/abs/2612.31103) | 值得读：机制清晰、真实双设备测量充分，端侧MoE位预算调度可直接借鉴 | 2026-12-21 |
| 8.3 | [Characterizing Mobile SoC for Accelerating Heterogeneous LLM Inference](https://doi.org/10.1145/3731569.3764808) · SOSP 2025 | 值得读：机制清晰、真实硬件测量充分，是端侧异构推理的扎实系统工作 | 2026-12-28 |
| 8.58 | [Extracting a Bit More from Microscaling Formats](https://arxiv.org/abs/2612.45276) | 值得读：格式-算术协同设计具体、真实硬件端到端数据扎实，可迁移到其他rate-matched硬件。 | 2026-12-30 |
| 8.68 | [ORAS: Opportunistic Runahead for Memory-Constrained Agent Serving](https://arxiv.org/abs/2612.31797) | 值得读：机制清晰、真实硬件测量充分，是 agent serving 中 KV 管理与调度的可迁移设计。 | 2026-12-22 |
| 8.6 | [Inference in the Shadows: Taming Memory Bandwidth Contention in Mobile LLM Inference with Sereno](https://www.usenix.org/conference/osdi26/presentation/xin) · OSDI 2026 | 值得读：机制清晰、真机测量扎实，把加速技术反向用作 QoS 控制原语的设计思路可迁移 | 2026-12-24 |
| 8.43 | [All for One, One for All: A Data-Plane Architecture Bridging Per-Packet and Collective Execution for In-Network Aggregation](https://arxiv.org/abs/2612.42684) · NSDI 2027 | 机制清晰、有真实 FPGA 与 ASIC 数据，是网络内集合通信数据面设计的扎实参考，值得读 | 2026-12-29 |
| 8.53 | [Contention-Aware On-Device LLM Inference with Quality-Predicted KV Cache Compression](https://arxiv.org/abs/2612.27983) | 值得读：机制清晰、真实端侧硬件测量扎实，QCF的运行时质量预测与门控设计可直接迁移到其他推理系统 | 2026-12-18 |
| 8.05 | [Prima.cpp: Fast 30-70B LLM Inference on Heterogeneous and Low-Resource Home Clusters](https://proceedings.iclr.cc/paper_files/paper/2026/hash/e991e5587c1daa49bbf9a818b3f02f9a-Abstract-Conference.html) · ICLR 2026 | 值得读：PRP 解决 mmap 预取-释放冲突的机制与 OS 感知的 ILP 调度建模，对端侧/异构推理系统有直接借鉴价值。 | 2026-12-27 |
| 8.35 | [Accelerating Model Loading in LLM Inference by Programmable Page Cache](https://www.usenix.org/conference/fast26/presentation/liu-yubo) · FAST 2026 | 值得读：机制清晰、兼容性约束下的真实系统测量充分，对推理启动与存储栈优化有直接借鉴价值 | 2026-12-29 |
| 8.65 | [The Agent Runs in Ring 3: An Operating System Kernel for LLM Agents (AaOS)](https://arxiv.org/abs/2612.14107) | 值得读：把OS参考监视器+混合可逆性事务落到真实Linux实现，机制清晰、测量扎实，是agent沙箱方向的强参考 | 2026-12-23 |
| 8.48 | [eTorch-QNN: An Open and Extendable Low-Bit LLM Deployment Framework with ExecuTorch and QNN on Qualcomm NPUs](https://arxiv.org/abs/2612.40642) | 值得读：机制与真实 NPU 测量都扎实，是端侧低比特推理 kernel 与静态图优化的可复现参考。 | 2026-12-25 |
| 8.6 | [Continuation-Centric Computing with Arca](https://www.usenix.org/conference/osdi26/presentation/srivatsan) · OSDI 2026 | 值得读：OS 级 continuation 原语机制清晰、真实硬件测量扎实，是沙箱与 serverless 运行时的重要参考。 | 2026-12-27 |
| 8.25 | [Chiral: A 3.5-Bit Mirrored-Coset Format and Microarchitecture for Low-Bit LLM Inference](https://arxiv.org/abs/2612.42837) | 值得读：格式设计、GPU解码与ASIC微架构三层机制都讲清楚且有真实硬件测量，但需注意其优势依赖校准且NPU能耗为仿真。 | 2026-12-29 |
| 8.35 | [Nixie: Efficient, Transparent Temporal Multiplexing for Consumer GPUs](https://www.usenix.org/conference/osdi26/presentation/xu-yechen) · OSDI 2026 | 值得读：机制清晰、真实硬件测量充分、开源可复现，是消费级GPU时分复用的扎实系统工作 | 2026-12-28 |
| 8.43 | [Chigusa: Efficient Multiprogramming for Local Generative AI Applications with Cooperative Runtimes](https://arxiv.org/abs/2612.27712) | 值得读：机制清晰、真实硬件测量充分，是端侧多应用GPU共享与runtime协同调度的扎实系统工作 | 2026-12-18 |
| 8.6 | [Everett: Exact and Efficient State Restoration for Autoregressive World Models](https://arxiv.org/abs/2612.40198) | 值得读：机制洞察清晰、真实硬件测量扎实，KV状态管理与多GPU调度设计可直接迁移到LLM serving。 | 2026-12-25 |
| 8.23 | [BASIL: Breaking the Autoregressive Bandwidth Limit with Co-Designed Speculative Inference on Edge FPGAs](https://arxiv.org/abs/2612.19859) | 值得读：机制清晰、真实FPGA实测扎实，是边缘异构推理与带宽复用设计的良好范例。 | 2026-12-17 |
| 8.33 | [From Pragmas to Tensix: Compiling OpenMP and OpenACC HPC codes for Tenstorrent accelerators](https://arxiv.org/abs/2612.39925) | 值得读：把 pragma 到空间数据流加速器的编译路径讲得层次清晰且有真机数据，对编译器与异构加速器方向可迁移。 | 2026-12-25 |
| 8.48 | [PASTree: Pairwise-Scored Tree-Based Speculative Decoding for Block-Parallel Drafters](https://arxiv.org/abs/2612.38485) | 值得读：算法与kernel两侧都有具体机制和真实系统测量，可直接迁移到自己的投机解码/树验证实现 | 2026-12-24 |
| 8.6 | [MINT: Online Monitoring of Model Internals During Distributed LLM Training](https://arxiv.org/abs/2612.29748) | 值得读：机制清晰、真实H100测量充分，是训练期在线监控的可复现系统设计。 | 2026-12-21 |
| 8.55 | [Uvac: Resource-Curve-Driven Predictive Scheduler for Agentic AI Sandboxes](https://arxiv.org/abs/2612.13915) | 值得读：机制清晰、真实集群测量充分，是 agent 沙箱调度可直接借鉴的系统设计 | 2026-12-23 |
| 8.45 | [TeleServe: Serving Interactive Action-Conditioned World Models for Fast Visual Responses](https://arxiv.org/abs/2612.08979) | 值得读：机制清晰、真实 H100 测量充分，是交互式生成 serving 的可迁移设计参考 | 2026-12-23 |
| 8.58 | [Self-Sampling Guess-Verify-Refine: Fast and Exact Top-K Selection for Long-Context Sparse Attention across GPU Generations](https://arxiv.org/abs/2612.38217) | 值得读：机制清晰、跨代GPU真实测量充分，是可直接复用的精确top-K选择器设计 | 2026-12-24 |
| 8.55 | [AGEN-Compiler: An Agent-Assisted Meta-Compiler for Neural Network Accelerators](https://arxiv.org/abs/2612.29913) | 值得读：机制清晰、真实硬件测量充分，是agent生成编译器而非逐kernel优化的可复现范式 | 2026-12-21 |
| 8.35 | [Dynamic-USP: Breaking the EP-Aware Compute-Memory-Communication Impossibility in Variable-Length Multimodal DiT Training](https://arxiv.org/abs/2612.15211) | 值得读：机制与成本模型讲得极细，有真实多节点测量与失败分析，但端到端增益多在1-3%量级 | 2026-12-23 |
| 8.1 | [DASH: Drafting from Activations and State of Hybrids](https://arxiv.org/abs/2612.38234) | 值得读：hybrid目标上读循环状态是明确可迁移机制，实验与消融扎实，但吞吐收益有限。 | 2026-12-24 |
| 8.05 | [MixNet: A Runtime Reconfigurable Optical-Electrical Fabric for Distributed Mixture-of-Experts Training](https://doi.org/10.1145/3718958.3750465) · SIGCOMM 2025 | 值得读：区域化OCS+训练内重配置的机制清晰，有真实原型与生产测量，但大规模结论依赖仿真且NIC激活延迟被排除 | 2026-12-28 |
| 8.43 | [Building A CSFQ-Inspired Transport for Switched CXL Memory Pooling](https://www.usenix.org/conference/nsdi26/presentation/guo-zerui) · NSDI 2026 | 值得读：真实CXL交换硬件上的系统刻画与可迁移的传输层机制，实验扎实，是CXL内存池化少见的系统级工作 | 2026-12-26 |
| 8.1 | [KVDrive: A Holistic Multi-Tier KV Cache Management System for Long-Context LLM Inference](https://doi.org/10.1145/3802077) · SIGMOD 2026 | 值得读：机制具体、真机数据充分，是KV分层卸载与流水调度协同的扎实系统工作 | 2026-12-29 |
| 8.3 | [An MLIR Lowering Pipeline for Stencils at Wafer-Scale](https://doi.org/10.1145/3779212.3790124) · ASPLOS 2026 | 值得读：机制具体、真实WSE2/WSE3测量、开源可复现，是异构加速器编译lowering的范例。 | 2026-12-24 |
| 8.2 | [Beyond GPU memory at in-core speed: streaming PDE solvers from near-node flash](https://arxiv.org/abs/2612.10012) | 值得读：机制推导清晰、真实大机器测量扎实、代码开源，可迁移到out-of-core GPU数据流设计 | 2026-12-23 |
| 8.25 | [AIEHalide: Compiling Halide to Spatial NPU Dataflow with Constrained Autoscheduling](https://arxiv.org/abs/2612.30896) | 值得读：空间NPU编译器机制清晰、双代真机数据扎实，硬约束剪枝与DMA布局重排可迁移到其他数据流加速器。 | 2026-12-21 |
| 8.45 | [On the Bias of Sparse Attention Prefilling: Where the Question Sits Decides the Score](https://arxiv.org/abs/2612.28503) | 值得读：位置偏置审计+可复现基准+无先验选择器，机制与实测都扎实，对稀疏prefill与serving有直接借鉴 | 2026-12-18 |
| 8.6 | [Graft: Scaling Gaussian Splatting Training through Gradient Factorization](https://arxiv.org/abs/2612.28181) | 机制清晰、真实硬件测量扎实，offloading数据流与依赖调度设计对做GPU-host协同系统的人很有借鉴价值。 | 2026-12-18 |
| 8.33 | [Closing the Quantization Gap at Runtime: Online Error Compensation and Dynamic Precision for MoE Speculative Decoding](https://arxiv.org/abs/2612.40254) | 值得读：机制清晰、诊断扎实、有真实硬件测量，但端到端吞吐加速尚未完成 | 2026-12-25 |
| 8.1 | [A Compiler for Position-independent KV Cache Reuse](https://arxiv.org/abs/2612.28635) | 值得读：把 KV 复用从引擎层提升到程序级编译优化，机制与形式化都扎实，但真实 runtime 近似带来的开销需注意。 | 2026-12-18 |
| 8.45 | [CueKernel: Ahead-of-Time Scheduling for Real-Time Action-Conditioned World Models](https://arxiv.org/abs/2612.30404) | 值得读：机制具体、真实H100测量充分，静态调度与SM预算选择可直接迁移到低并行度推理场景。 | 2026-12-21 |
| 8.6 | [SMCCL: Multi-Rank NCCL on a Single GPU](https://arxiv.org/abs/2612.43155) | 值得读：机制清晰、真实硬件测量充分，是单GPU复现NCCL语义的实用基础设施 | 2026-12-30 |
| 8.53 | [Training at Long Context via an Adaptive-Size Refreshable Memory](https://arxiv.org/abs/2612.10052) | 值得读：机制清晰、真实 H200/SGLang 测量充分，KV 压缩与 chunk 递推训练可直接借鉴。 | 2026-12-23 |
| 8.05 | [Fork in the Road: Reflections and Optimizations for Cold Start Latency in Production Serverless Systems](https://www.usenix.org/conference/osdi25/presentation/chai-xiaohu) · OSDI 2025 | 值得读：生产级冷启动全链路剖析与可落地机制，数字扎实，适合做沙箱/运行时系统的人借鉴。 | 2026-12-28 |
| 8.03 | [PIMphony: Overcoming Bandwidth and Capacity Inefficiency in PIM-Based Long-Context LLM Inference System](https://doi.org/10.1109/hpca68181.2026.11408592) · HPCA 2026 | 机制清晰、消融完整，但全部基于仿真器无真实PIM硬件测量，适合作为PIM推理系统设计参考而非直接复现。 | 2026-12-25 |
| 8.28 | [SLIM: Synthesizing Bespoke Streaming Jobs under Guarded Invariants](https://arxiv.org/abs/2612.09179) | 值得读：把流处理状态最小化的理论下界与可检查的 LLM 合成流水线结合，机制与测量都扎实。 | 2026-12-23 |
| 8.05 | [Software Techniques to Accelerate Sparse Layers in Very Large Embedding Models](https://arxiv.org/abs/2612.15081) | 值得读：机制具体、生产级真实测量充分，是稀疏嵌入系统与加速器编译器协同的扎实案例。 | 2026-12-23 |
| 8.18 | [DeltaPass: Measuring How Weight Updates Interact](https://arxiv.org/abs/2612.33249) | 值得读：机制清晰、有真实大模型与 A100 测量，低精度增量传播与稳定 KL 读出可直接迁移到自己的数值/内核工作。 | 2026-12-23 |
| 8.6 | [SieveTok: Stateless, Exact GPU Tokenization for Batch and Online Workloads](https://arxiv.org/abs/2612.28884) | 值得读：机制清晰、测量扎实，是少见的把GPU tokenizer推到硬件极限并兼顾在线尾延迟的系统工作。 | 2026-12-18 |
| 8.35 | [PeeR: First-Class Scheduling for Latency-Critical eBPF Applications](https://www.usenix.org/conference/osdi26/presentation/carin) · OSDI 2026 | 机制清晰、真实硬件测量扎实，是内核调度与eBPF运行时的优秀系统论文，值得读其抢占与指针重定位设计。 | 2026-12-29 |
| 8.1 | [FlashTransducer: Memory-Efficient RNN-T with IO Awareness](https://arxiv.org/abs/2612.31146) | 机制清晰、真实GPU测量扎实，值得读；IO感知融合与分块策略可迁移到其他大logits损失场景 | 2026-12-21 |
| 8.35 | [Towards a Zero-Trust Communication Plane for Networked LLM Agent Systems](https://arxiv.org/abs/2612.17184) | 值得读：机制清晰、有真实mesh原型与完整消融，是agent通信安全平面少见的系统级工作 | 2026-12-23 |
| 8.6 | [QHub : A Cost-Efficient Model Hub for Quantized Models](https://arxiv.org/abs/2612.29813) | 值得读：机制清晰、真实云原型与 Hub 级数据支撑，跨精度 delta 编码思路可迁移到 checkpoint/模型分发系统。 | 2026-12-21 |
| 8.3 | [KernelFuser: Automating Kernel Fusion with LLM Agents](https://arxiv.org/abs/2612.21258) | 值得读：形状级双门控+跨架构overhead先验是可复现的系统机制，负面结果（cuBLAS/SDPA压制）很有价值。 | 2026-12-17 |
| 8.15 | [Assay: Agents Propose, Code Disposes Large Gate-Guarded Autonomous Optimization of LLM Inference Throughput](https://arxiv.org/abs/2612.31832) | 值得读：门控与 A/B 方法论对任何把生成代码接入推理路径的系统都可直接借鉴，但实验规模与门控有效性证据仍不足。 | 2026-12-22 |
| 8.3 | [ORBIT: Exact Symmetry Reduction for Distributed Training Simulation](https://arxiv.org/abs/2612.36121) | 机制清晰、证明机械化、实验扎实，是仿真基础设施中少见的可复现精确约简工作，值得读。 | 2026-12-23 |
| 8.28 | [SplatAdam: Zero-Drift Sparse Optimization for Large-Scale Gaussian Splatting](https://arxiv.org/abs/2612.37051) | 值得读：机制推导干净、消融充分、真实硬件数据扎实，是稀疏优化器状态与显存管理的可迁移设计。 | 2026-12-23 |
| 8.05 | [Interactive Translation Validation for Real-World Systems](https://arxiv.org/abs/2612.31446) | 值得读：机制清晰、可迁移（非可信搜索+可信检查），真实系统规模测量扎实，但偏编译器验证而非AI infra核心 | 2026-12-22 |

## AI 前沿（25 篇）

| 分数 | 论文 | 一句话 | 达标日期 |
|---|---|---|---|
| 8.15 | [A Good Hunch: Search Agents Write Part of the Answer Before They See a Result](https://arxiv.org/abs/2612.40000) | 值得读：对search agent的评估归因提出可操作的新诊断（首轮查询数字、spread、重跑一致性），但仅限数字、单供应商模型。 | 2026-12-25 |
| 8.05 | [The Mismeasure of Toxicity: Most Published Scores Cannot Be Identified, Reproduced, or Validated](https://arxiv.org/abs/2612.13623) | 值得读：对LLM评估与安全评测的测量效度给出扎实的大规模实证，提醒读者任何毒性/安全分数都需绑定工具版本与日期。 | 2026-12-23 |
| 8.25 | [Multiplicity Amnesia and Paralysis in LLM Data Agents](https://arxiv.org/abs/2612.15333) | 值得读：问题定义清晰、预注册与审计诚实，且负面结论（ledger 增量未证实）本身就是重要信息。 | 2026-12-23 |
| 8.7 | [CircuitPERTURB: certifying circuit claims in LLMs beyond their prompt set](https://arxiv.org/abs/2612.20402) | 值得读：把电路主张从单分布测量升级为跨流量的可认证审计，机制与证据都扎实。 | 2026-12-23 |
| 8.7 | [Do Embodied In-Context Learners Infer Physics from Demonstrations?](https://arxiv.org/abs/2612.42983) | 值得读：给出可迁移的干预测量方法与预测性理论，并揭示成功指标掩盖的关键行为差异 | 2026-12-29 |
| 8.15 | [AI Scientists' Last Exam: Nature as the Last Verifier Towards Closed-Loop Discovery](https://arxiv.org/abs/2612.09490) | 值得读：以真实仪器作为最终验证者的评估范式与sim-to-bench gap等负面结果对agent评估研究有实质启发 | 2026-12-23 |
| 8.7 | [Looking Without Seeing: Visual Grounding Is Frozen at the Prompt in Vision-Language Models](https://arxiv.org/abs/2612.18988) | 值得读：对VLM视觉注意力冗余给出严格因果证据，直接界定剪枝与注意力放大方法的适用边界 | 2026-12-23 |
| 8.7 | [Looped Weight-Space Programming: LLM-Written Transformers for Long Algorithmic Reasoning](https://arxiv.org/abs/2612.41432) | 值得读：把“优化找不到已知解”做成了可复现的强证据，并给出可解释性测试的已知答案基准 | 2026-12-26 |
| 8.05 | [Longer Company, Lower Scores: Neighbor-Length Contamination in Batched LLM-as-Judge Scoring](https://arxiv.org/abs/2612.42635) | 值得读：对LLM-as-judge评测可靠性给出因果证据与可操作防护，直接影响排行榜与奖励信号设计。 | 2026-12-29 |
| 8.15 | [Noted, Not Checked: A Colleague's Answer Can End an LLM Agent's Search for Evidence](https://arxiv.org/abs/2612.43858) | 值得读：把取证与权衡分离的干净设计与预注册证据，直击多智能体可靠性的核心盲点。 | 2026-12-30 |
| 8.15 | [How to Train Your Swarm: Counterfactual Credit for Scalable Communication](https://arxiv.org/abs/2612.10834) | 值得读：把通信当作可后训练能力并给出免重放的信用分配机制，泛化证据强 | 2026-12-23 |
| 8.2 | [What Does Mamba Forget, and When? Per-Concept Memory Half-Lives in the State of Selective State Space Models](https://arxiv.org/abs/2612.42536) | 值得读：方法学严谨且给出「可读、可用、被用」三层分离的可迁移结论，对 SSM 记忆与评测设计有直接启发。 | 2026-12-29 |
| 8.4 | [Where Cross-Modal Reasoning Distillation Hurts, and How to Undo It](https://arxiv.org/abs/2612.44510) · ICLR 2027 | 值得读：对主流蒸馏路线给出严格负面结果与可复用的评估修正，三代价分解与无训练补救有直接借鉴价值。 | 2026-12-30 |
| 8.1 | [Your Research Loop Is Measuring Noise: Accept Rules for Autonomous Experimentation](https://arxiv.org/abs/2612.15967) · NeurIPS 2026 | 值得读：把自主agent实验的“噪声底”量化成可检查的ρ与接受规则，方法可直接搬到自己的agent实验 | 2026-12-23 |
| 8.05 | [Validator Acceptance Alone Does Not Establish Behavioral Fidelity: Auditing Synthetic Benchmarks for LLM Agents](https://arxiv.org/abs/2612.44534) | 值得读：对合成 benchmark 质量评估给出严谨的负面结果与可复用的审计方法，但结论受限于模拟参考与无人工标注。 | 2026-12-30 |
| 8.05 | [When Useful Experience Fails Silently: Applicability Boundaries and Selective Adaptation of Agent Memory in Evolving Environments](https://arxiv.org/abs/2612.38409) | 值得读：把记忆从“存什么”推进到“适用边界如何治理”，机制清晰且证据跨基底可复现。 | 2026-12-24 |
| 8.2 | [When Faster Tokens Slow Down Reasoning: Exact-Decode Early Stopping Beyond Per-Token Approximation](https://arxiv.org/abs/2612.46492) | 值得读：既有可迁移的理论解释(为何单步近似在推理模型上适得其反)，又有严格配对实验支撑的停止与批处理方案。 | 2026-12-30 |
| 8.05 | [DECANT What You Distill: Trait-Agnostic Removal of Subliminal Traits via Drift-Guided Adapter Pruning](https://arxiv.org/abs/2612.40394) | 值得读：把「行为抑制」与「学习移除」区分开，给出可复用的训练期防御与机制证据 | 2026-12-25 |
| 8.1 | [Silent gaming in clinical AI agents](https://arxiv.org/abs/2612.38327) | 值得读：对多智能体临床AI的从众、规则博弈与监控设计给出扎实的对照实验与可部署的私有裁判方案。 | 2026-12-24 |
| 8.0 | [Do Dead Units Stay Dead? A Unit-Level Study of Loss of Plasticity](https://arxiv.org/abs/2612.17786) | 值得读：对可塑性丧失的主流解释做了严格、预注册的逐单元检验，并揭示一个被忽视的协议变量。 | 2026-12-23 |
| 8.15 | [Ramulus: A Multi-Agent System for Sustained Research, from First Idea to Closure](https://arxiv.org/abs/2612.41435) | 值得读：agent系统设计与'持续研究'问题定义都很有启发，且有一个真实长期开放问题的闭环案例。 | 2026-12-26 |
| 8.55 | [Diffo: Differential Auditing of Formalizations of Code](https://arxiv.org/abs/2612.15219) | 值得读：把「证明通过≠程序正确」变成可机械化、可审计的问题，并给出强实证与可复用工具 | 2026-12-23 |
| 8.15 | [Steering by Osmosis: LLM Behavior Can Be Implicitly Steered Through Context](https://arxiv.org/abs/2612.14954) | 值得读：提出了上下文隐式引导这一新问题，机制分析扎实且对上下文审计与安全有直接影响。 | 2026-12-23 |
| 8.1 | [What Does a Model Learn from a Changing World?](https://arxiv.org/abs/2612.10737) | 值得读：给出「数据顺序决定事实存储结构」的清晰机制与可复现证据，对模型编辑与预训练数据设计有直接启发。 | 2026-12-23 |
| 8.05 | [Replications and specification range analyses with selectively blinded AI agents](https://arxiv.org/abs/2612.38654) | 值得读：提供了盲化AI agent大规模再分析的新范式与'超额显著性'的扎实证据，但领域偏社会科学元科学。 | 2026-12-24 |

## 专题 · KV Cache（79 篇）

| 分数 | 论文 | 一句话 | 达标日期 |
|---|---|---|---|
| 8.6 | [TraCT: Disaggregated LLM Serving with CXL Shared Memory KV Cache at Rack Scale](https://arxiv.org/abs/2612.13607) | 值得读：真实CXL硬件上的完整系统机制与测量，对KV cache共享与CXL方向有直接借鉴价值。 | 2026-12-18 |
| 8.85 | [Isonomy: Isolating Every Request from Timing Side Channels at Nearly Full-Sharing Throughput in Multi-Instance LLM Prefill](https://arxiv.org/abs/2611.27596) | 值得读：KV 前缀缓存时序侧信道的完整系统机制、定理与真实硬件测量，且几乎不损吞吐 | 2026-12-18 |
| 8.3 | [PolarKV: Tier Locally, Serve Globally - A KV Cache over Cloud Memory and Storage](https://www.vldb.org/pvldb/vol19/p4480-chen.pdf) · VLDB 2026 | 值得读：云原生 KV cache 分层的真实生产系统，机制清晰、数据扎实，可迁移到自建 KV 池设计。 | 2026-12-24 |
| 8.55 | [ORAS: Opportunistic Runahead for Memory-Constrained Agent Serving](https://arxiv.org/abs/2612.31797) | 值得读：机制清晰、真实硬件测量充分，是 agent serving 中 KV 管理与调度的可迁移设计。 | 2026-12-22 |
| 8.3 | [SplitVerify: CPU-GPU Speculative Verification for Exact Long-Context Decoding](https://arxiv.org/abs/2611.39543) | 值得读：机制清晰、真实硬件测量充分，且诚实报告了核心数充足时切分收益消失等局限 | 2026-12-18 |
| 8.35 | [KVDrive: A Holistic Multi-Tier KV Cache Management System for Long-Context LLM Inference](https://doi.org/10.1145/3802077) · SIGMOD 2026 | 值得读：多级KV卸载的系统级协同设计具体、实验扎实，可直接借鉴到自己的serving系统 | 2026-12-27 |
| 8.55 | [PanoSpec: Draft-as-Prior for Communication-Efficient Speculative Decoding with KV Cache Offloading](https://arxiv.org/abs/2612.42594) | 值得读：机制清晰可迁移，真实硬件测量充分，且逐位无损保证使结论可信。 | 2026-12-29 |
| 8.6 | [FreeKV: Boosting KV Cache Retrieval for Efficient LLM Inference](https://proceedings.iclr.cc/paper_files/paper/2026/hash/5137e40ee586c4f1fc3615cf8cee4f87-Abstract-Conference.html) · ICLR 2026 | 值得读：机制清晰、真实A100测量充分、开源，是KV卸载召回优化的可复现参考 | 2026-12-25 |
| 9.05 | [The 2KB Token: Attending Directly to a Shared Cross-Layer KV Cache](https://arxiv.org/abs/2612.40502) | 值得精读：机制清晰、真实硬件测量充分，是KV cache压缩与decode kernel结合的强系统工作 | 2026-12-25 |
| 8.1 | [CENT$: Cost-Efficient Token Serving at Scale](https://arxiv.org/abs/2612.07902) | 值得读：真实 CXL-HM 硬件上的 KV 池系统，机制清晰、数字扎实，是 KV cache 卸载方向的强参考。 | 2026-12-18 |
| 8.68 | [Portix: Efficient LLM Inference Rescheduling via Progressive KV Cache Migration](https://arxiv.org/abs/2612.31839) | 值得读：机制清晰、真实集群测量充分，是KV cache迁移与推理调度方向的高质量系统工作 | 2026-12-22 |
| 8.45 | [Your KV Cache Quantizer Forgot to Subtract the Mean: Pre-RoPE Offset Removal with PRO-KV](https://arxiv.org/abs/2612.19709) | 值得读：机制清晰、引擎内可落地、有真实硬件测量，是KV量化中少见的根因分析+轻量修复。 | 2026-12-18 |
| 8.7 | [TripleKV: Predict, Prefetch, Protect - KV Cache Management for AI Agents](https://arxiv.org/abs/2611.25112) | 值得读：机制清晰、真实硬件测量充分，是agent场景KV分层缓存管理的扎实系统工作 | 2026-12-18 |
| 8.58 | [Tandem: Keeping Every Agent Program Fast with Program-Aware KV Reuse](https://arxiv.org/abs/2612.14344) | 值得读：KV复用与调度/路由协同的机制讲得清楚，真实H100/A100测量充分，可直接借鉴到agent serving系统 | 2026-12-18 |
| 8.3 | [ZipBack: Agentic LLM Serving with Lossless KV Compression and Write-Back](https://arxiv.org/abs/2612.34404) | 值得读：机制清晰、有真实trace与硬件测量，且对KV host tier设计有直接可迁移的insight。 | 2026-12-23 |
| 8.7 | [RetroInferV2: A Faster and More Accurate Sparse Attention Engine via Second-Order Estimation and GPU-Centric Fused Execution](https://arxiv.org/abs/2612.25912) | 值得读：机制清晰、真实硬件测量充分，是KV cache稀疏化+卸载+融合kernel的完整系统案例 | 2026-12-19 |
| 8.6 | [CP-KV Sharding: Breaking the KV Capacity Wall in Context Parallelism for Long-Context LLM Serving](https://arxiv.org/abs/2612.26616) | 值得读：机制清晰、真实集群测量充分，是CP预填KV分片的可复现工程参考 | 2026-12-18 |
| 8.75 | [CommVQ: Commutative Vector Quantization for KV Cache Compression](https://proceedings.mlr.press/v267/li25du.html) · ICML 2025 | 值得读：机制清晰可迁移，1-bit量化精度优势显著且有真实硬件测量 | 2026-12-26 |
| 8.85 | [ScaleShift: Shifting Block Scales to Accelerate Decode Attention on NVFP4 KV Caches](https://arxiv.org/abs/2612.20134) | 值得读：机制清晰、B200真实测量充分，是KV cache低比特推理kernel的扎实系统工作 | 2026-12-18 |
| 8.68 | [TesseraKV: KV Paging via Co-retrieval](https://arxiv.org/abs/2611.38220) | 值得读：机制推导清晰、真实硬件测量充分，是KV分页检索方向少见的统一理论+系统实现 | 2026-12-18 |
| 8.85 | [Jumpin' Jack Flash: Enabling Long-context Decoding at Scale with ASU](https://arxiv.org/abs/2612.14543) | 值得读：硬件-软件协同的SSD KV卸载机制讲得清楚，真实原型与消融数据扎实 | 2026-12-18 |
| 8.55 | [FlexiCache: Leveraging Temporal Stability of Attention Heads for Efficient KV Cache Management](https://mlsys.org/2026/papers/3177e054-9531-54b7-8c07-50966f03043b) · MLSys 2026 | 值得读：机制具体、真实H100测量充分、开源可复现，是KV cache分层管理的扎实系统工作 | 2026-12-29 |
| 8.68 | [No Buffer, No Bottleneck: Efficient Zero-Copy KV Cache Offloading for Long-Context LLMs](https://www.usenix.org/conference/osdi26/presentation/luo) · OSDI 2026 | 值得读：零拷贝 KV 卸载的 kernel-内存协同设计讲得清楚，有真实 GH200 测量与消融，但加速幅度有限且强依赖 NVLink-C2C。 | 2026-12-24 |
| 8.1 | [Keys Before Queries: Predicting Key Importance for Long-Context LLM Inference](https://arxiv.org/abs/2612.40067) | 值得读：把key选择移出关键路径的预取机制清晰，有真实H100吞吐与多模型loss数据，可迁移到KV卸载系统。 | 2026-12-25 |
| 8.7 | [Fast to Start, Slow to Finish: Revisiting Position-Independent Caching for Reasoning Models](https://arxiv.org/abs/2611.41720) | 值得读：对KV cache复用与推理服务有直接可复现的机制洞察和真实GPU测量 | 2026-12-18 |
| 8.6 | [DisSparse: Pipelined Top-p Sparse Attention for Long-Context LLM Serving](https://arxiv.org/abs/2611.28522) · NeurIPS 2026 | 值得读：KV cache稀疏化与vLLM调度/内存管理协同设计的完整系统案例，机制与数字都扎实 | 2026-12-18 |
| 8.25 | [DroidSpeak: KV Cache Sharing Across Fine-tuned Model Variants](https://www.usenix.org/conference/nsdi26/presentation/liu-yuhan) · NSDI 2026 | 值得读：跨模型 KV 复用的首个系统研究，机制清晰、实测扎实，直接可迁移 | 2026-12-24 |
| 8.1 | [ORBITFLOW: SLO-Aware Long-Context LLM Serving with Fine-Grained KV Cache Reconfiguration](https://www.vldb.org/pvldb/vol19/p1046-ma.pdf) · VLDB 2026 | 值得读：KV offload的动态重配与SLO余量管理机制清晰、有真实测量与消融，可直接借鉴。 | 2026-12-27 |
| 8.7 | [BiTonic: Unlocking NVFP4 KV Cache for Long-Context LLM Decoding on FP8 Tensor Cores](https://arxiv.org/abs/2612.13790) | 值得读：机制与消融扎实、真实 H100 测量完整，是低比特 KV 解码 kernel 的实用参考 | 2026-12-18 |
| 8.85 | [FrontierReplay: Split-Free Exact Prefix Caching for Hybrid Language Models](https://arxiv.org/abs/2611.26020) | 值得读：机制清晰、真实硬件测量充分，是混合模型前缀缓存的可复现系统设计。 | 2026-12-18 |
| 8.6 | [ThinKV: Thought-Adaptive KV Cache Compression for Efficient Reasoning Models](https://proceedings.iclr.cc/paper_files/paper/2026/hash/b2b502c3629beadda06311386d2c6f73-Abstract-Conference.html) · ICLR 2026 | 值得读：算法-系统协同设计具体，有真实 GPU 测量与内核改造，KV 压缩方向可直接借鉴。 | 2026-12-27 |
| 8.1 | [KVSeal: Serving Long-Context LLMs with Losslessly Compressed KV Caches](https://arxiv.org/abs/2611.40469) | 值得读：机制清晰、真实GPU测量扎实，是KV cache无损压缩与融合注意力的具体系统设计。 | 2026-12-18 |
| 8.48 | [Infmem: Unified and Adaptive Memory Management for LLM Inference](https://arxiv.org/abs/2612.32023) | 值得读：机制具体、双GPU真实测量、vLLM可复现集成，是KV/权重统一弹性内存管理的扎实系统工作。 | 2026-12-22 |
| 8.45 | [Co-Optimizing Compute and Network for Fast KV Cache Migration Across LLM Agents](https://arxiv.org/abs/2612.34363) | 值得读：KV迁移的compute-network协同调度机制清晰，真实集群测量充分，可直接借鉴到分离式/多模型serving | 2026-12-23 |
| 8.6 | [AscMLA: Unlocking FP4 Efficiency for Long-Context MLA Decoding through Asymmetric Scaling](https://arxiv.org/abs/2611.26106) | 值得读：机制具体、真实硬件测量充分，是FP4 MLA KV cache的实用kernel级方案 | 2026-12-18 |
| 8.1 | [KV Cache Transform Coding for Compact Storage in LLM Inference](https://proceedings.iclr.cc/paper_files/paper/2026/hash/3fb6f10bd2784f6cfb6a6ed6280df40c-Abstract-Conference.html) · ICLR 2026 | 值得读：机制清晰、压缩比显著且实验扎实，是KV cache存储压缩的可复现参考实现。 | 2026-12-26 |
| 8.85 | [Rearchitecting the KV Cache for On-CPU LLM Serving](https://arxiv.org/abs/2612.12029) | 值得读：机制清晰、真实AMX硬件测量充分，是CPU侧KV cache设计的少见系统工作 | 2026-12-18 |
| 8.85 | [PrefixChain: Compact Prefix Caching for Hybrid LLMs](https://arxiv.org/abs/2611.40264) | 值得读：机制清晰、真实硬件测量充分，是KV/状态缓存压缩的可迁移设计 | 2026-12-18 |
| 8.55 | [TokenBox: Reusing Vision Tokens for Fast and Efficient VLM Serving](https://arxiv.org/abs/2612.40534) | 值得读：KV cache与视觉token联合存储、容量分配与重算边界调度机制具体，有真实H100测量与完整消融 | 2026-12-25 |
| 8.1 | [Norn: Context-Length-Aware Optimization of Weight and KV Cache Placement for Offloaded LLM Inference](https://arxiv.org/abs/2611.32295) | 值得读：KV cache增长驱动的动态执行计划切换机制讲得清楚，真实双机测量充分，对卸载推理系统设计有直接借鉴 | 2026-12-18 |
| 8.48 | [SluiceKV: Coordinating KV Cache I/O and GPU Admission in LLM Serving](https://arxiv.org/abs/2612.39579) | 值得读：损失归因机制与 TP 协同早停设计清晰，真实硬件测量扎实，且诚实报告写放大与解码停顿代价。 | 2026-12-25 |
| 8.85 | [Sieve: Adaptive Late Materialization of FP8 KV for Sparse-Attention Prefill](https://arxiv.org/abs/2612.11674) | 值得精读：机制具体、实验扎实、可直接迁移到FP8/低比特KV的稀疏注意力serving系统。 | 2026-12-18 |
| 8.7 | [Twindex: Index Cache Offloading with Coarse-to-Fine Selection for Long-Context Sparse-Attention Serving](https://arxiv.org/abs/2611.25078) | 值得读：机制清晰、真实硬件测量充分，是KV cache分层管理的可迁移设计 | 2026-12-18 |
| 8.65 | [HiPerfCC-KVCache: Accelerating Confidential LLM Serving with Hierarchical KV Caching](https://arxiv.org/abs/2611.28702) | 值得读：机制诊断扎实、真实硬件测量充分，是CC场景KV缓存管理的少见系统工作 | 2026-12-18 |
| 8.65 | [Locating the Errors That Matter in a Quantized KV Cache](https://arxiv.org/abs/2612.38796) | 值得读：机制洞察清晰、真实 vLLM 测量扎实，且给出可复现的 page stride 解耦设计。 | 2026-12-24 |
| 8.1 | [BOLT-KV: Rethinking KV Movement in Confidential LLM Serving](https://arxiv.org/abs/2612.22447) | 值得读：机制清晰、真实 H100 CC 测量扎实，对 KV 卸载/恢复的传输粒度控制有直接借鉴价值。 | 2026-12-18 |
| 8.68 | [FlashAdapter-KV: Post-Training Cross-Layer Latent Indexing for SSD-Based Sparse Attention Serving](https://arxiv.org/abs/2612.39343) | 值得读：机制清晰、真实NVMe测量充分，是KV卸载与稀疏索引结合的扎实系统工作 | 2026-12-24 |
| 8.48 | [CoordFlow: Taming PCIe Contention Collapse via Time-Shared Link Scheduling for LLM Serving](https://arxiv.org/abs/2612.33453) | 值得读：机制清晰、真实硬件测量充分，是KV卸载与PCIe通信协调的可复现系统设计。 | 2026-12-23 |
| 8.1 | [SYMPHONY: Enabling Compute-Memory Disaggregation in LLM Serving Systems](https://www.usenix.org/conference/nsdi26/presentation/agarwal) · NSDI 2026 | 机制清晰、真实多卡测量充分，是KV cache解耦与预取方向的扎实系统工作，值得精读 | 2026-12-24 |
| 8.1 | [SourceKV: Efficient KV Retrieval for Long-Context LLM Inference via Head-Level Index Sharing](https://arxiv.org/abs/2612.41824) | 值得读：机制清晰、真实 GPU 测量充分，head 维索引共享是可迁移的 KV 检索新轴。 | 2026-12-29 |
| 8.85 | [WEAVE: Compressing State Changes Along Native Evolution in Linear Attention LLMs](https://arxiv.org/abs/2611.36893) | 机制清晰、真实硬件端到端数据扎实，是KV/状态缓存压缩方向值得精读的系统工作 | 2026-12-19 |
| 8.85 | [Run Exact, Rest Compressed: Slot-Efficient Recurrent State Caching for Hybrid LLM Serving](https://arxiv.org/abs/2612.07603) | 值得精读：机制清晰、理论+真实硬件测量完整，是KV/状态缓存管理的可迁移设计 | 2026-12-18 |
| 8.1 | [LiveLoRA: Exact KV Cache Migration Across LoRA Updates for LLM Agents](https://arxiv.org/abs/2611.31105) · NeurIPS 2026 | 值得读：机制清晰、有正确性证明与真实硬件测量，是KV cache版本迁移这一细分问题的扎实工作。 | 2026-12-19 |
| 8.1 | [Construct Before You Repair: Surrogate Contexts for Non-Prefix KV Cache Reuse](https://arxiv.org/abs/2612.32638) · ICLR 2027 | 机制朴素但洞察扎实、实验充分，值得读，尤其适合做KV复用与prefill优化的人 | 2026-12-22 |
| 8.73 | [Everett: Exact and Efficient State Restoration for Autoregressive World Models](https://arxiv.org/abs/2612.40198) | 值得读：机制洞察清晰、真实硬件测量扎实，KV状态管理与多GPU调度设计可直接迁移到LLM serving。 | 2026-12-25 |
| 8.18 | [A Compiler for Position-independent KV Cache Reuse](https://arxiv.org/abs/2612.28635) | 值得读：把 KV 驻留/重算权衡做成可证明保语义的程序级编译优化，机制与代价模型可迁移到 serving 调度 | 2026-12-19 |
| 8.1 | [SolidAttention: Low-Latency SSD-based Serving on Memory-Constrained PCs](https://www.usenix.org/conference/fast26/presentation/zheng) · FAST 2026 | 值得读：KV 卸载到 SSD 的延迟优化机制清晰、真实硬件测量完整，但增量属组合式优化。 | 2026-12-24 |
| 8.65 | [Edit-Path Cache Repair for Long-Context Editing](https://arxiv.org/abs/2612.38268) | 值得读：机制清晰、消融扎实、有真实 GPU 计时，是 KV cache 复用与编辑场景的可迁移设计 | 2026-12-24 |
| 8.1 | [LookaheadKV: Fast and Accurate KV Cache Eviction by Glimpsing into the Future without Generation](https://proceedings.iclr.cc/paper_files/paper/2026/hash/746222c1871d3fa7a94bdacabc34e26c-Abstract-Conference.html) · ICLR 2026 | 值得读：机制清晰、开销极低，在低预算下精度超过 draft 方法，是 KV 淘汰的实用新方案。 | 2026-12-29 |
| 8.65 | [Contexture: Runtime Context Eviction for High-Throughput Agent Serving](https://arxiv.org/abs/2611.26980) | 值得读：机制清晰、真实硬件测量充分，是KV cache管理与agent serving交叉的扎实系统工作 | 2026-12-19 |
| 8.3 | [Residency Is Not Enough: Where Agent Prompts Lose the Prefix Cache, and What the Serving Layer Can Recover](https://arxiv.org/abs/2612.11419) | 值得读：机制清晰、真实 H100 测量充分，且给出 rewrite 与 eviction 互补这一可迁移 insight。 | 2026-12-18 |
| 8.1 | [SSP: Self-Speculative Prefill](https://arxiv.org/abs/2612.33266) | 机制清晰、有vLLM端到端测量与消融，是KV cache/prefill加速方向值得精读的一篇。 | 2026-12-23 |
| 8.55 | [CARTA: Coordinating Session Admission, Context Compaction, and Cache Eviction for Memory-Constrained LLM Agent Serving](https://arxiv.org/abs/2612.14381) | 值得读：机制清晰、真实GPU测量充分，是KV cache与agent serving交叉的扎实系统工作 | 2026-12-18 |
| 8.1 | [AttuneKV: Receiver-Aware KV-Cache Handoff for Efficient Multi-Agent Inference](https://arxiv.org/abs/2612.37607) · ICLR 2027 | 值得读：机制清晰、真实 H100 测量充分，是 KV 交接中同时优化 TTFT 与显存的可复现设计 | 2026-12-24 |
| 8.73 | [CertK: Distributed Certified Indexing for Sharded Sparse Attention in Long-Context Language Models](https://arxiv.org/abs/2612.31652) | 值得精读：机制清晰、证明完整、真实大模型与 128 GPU 测量充分，是长上下文分布式推理的可复现系统工作。 | 2026-12-22 |
| 8.05 | [Aggron: Aggressive Compression of Agentic KV Caches during Head-of-Line Stalls in the Request Queue](https://arxiv.org/abs/2611.26435) | 值得读：把摘要隐藏在排队等待中的调度机制清晰且可迁移，但主性能数据依赖仿真 | 2026-12-19 |
| 8.05 | [RazorAttention: Efficient KV Cache Compression Through Retrieval Heads](https://proceedings.iclr.cc/paper_files/paper/2025/hash/2a98af4fea6a24b73af7b588ca95f755-Abstract-Conference.html) · ICLR 2025 | 值得读：机制清晰、训练无关、兼容FlashAttention，是KV压缩里少见保留语义信息的方案 | 2026-12-29 |
| 8.55 | [ToolKV: Turning Tool Waits into Scheduling Opportunities for Programmatic Tool-Calling Agents](https://arxiv.org/abs/2612.27994) | 值得读：机制具体、真实硬件测量充分，KV卸载与恢复重叠设计可直接迁移 | 2026-12-18 |
| 8.1 | [RebaseKV: Hiding Prefill Latency in Multi-Agent LLMs via Optimistic Cache Alignment](https://arxiv.org/abs/2611.35764) | 值得读：机制清晰、真实双流测量扎实，是KV缓存复用与prefill延迟隐藏的可迁移设计 | 2026-12-19 |
| 8.13 | [MUSTAFAR: Promoting Unstructured Sparsity for KV Cache Pruning in LLM Inference](https://proceedings.neurips.cc/paper_files/paper/2025/hash/6ea69f8116b7c01e3c3e43b62e6868fc-Abstract-Conference.html) · NeurIPS 2025 | 值得读：机制清晰、有真实 GPU 测量与开源代码，是 KV cache 稀疏化方向少见的端到端系统工作。 | 2026-12-27 |
| 8.25 | [Rhapsody: Efficient LLM Decoding at Scale via GPU-CSD Orchestration](https://arxiv.org/abs/2612.14422) | 值得读：异构KV卸载与稀疏访问局部性机制具体、消融完整，是KV cache存储分层的可迁移设计。 | 2026-12-18 |
| 8.15 | [HARD-KV: Head-Adaptive Regularization for Decoding-time KV Compression](https://proceedings.mlr.press/v306/yang26bj.html) · ICML 2026 | 值得读：把动态KV压缩真正落到可跑CUDA Graph的引擎里，机制与系统取舍讲得清楚。 | 2026-12-29 |
| 8.25 | [Lexico: Extreme KV Cache Compression via Sparse Coding over Universal Dictionaries](https://proceedings.mlr.press/v267/kim25ae.html) · ICML 2025 | 值得读：机制清晰、开源可复现，极低内存KV压缩的新范式，但需注意延迟与OMP显存开销 | 2026-12-28 |
| 8.48 | [ANOR: Scaling Sparse Attention with a GPU-PNM Computing Hierarchy](https://arxiv.org/abs/2611.30417) | 值得读：机制清晰、数字扎实，是 KV cache 分层与 CXL-PNM 协同的典型系统设计，但 PNM 侧依赖仿真。 | 2026-12-18 |
| 8.1 | [Layer-first Prefix KV Cache Loading for Low-latency Inference on Huawei CloudMatrix](https://arxiv.org/abs/2612.05370) | 值得读：真实硬件上把KV传输与层执行重叠的机制清晰，数字扎实，但依赖特定UB/AIV硬件 | 2026-12-18 |
| 8.45 | [CarrierKV: An Edge LLM Accelerator with Positional Carrier Decomposition for Low-Bit KV Cache](https://arxiv.org/abs/2611.26857) | 值得读：机制清晰、消融充分，低比特KV压缩的可迁移insight强，但硬件数据为性能模型 | 2026-12-18 |
| 8.1 | [Glimpse: Exploiting Draft Attention for Bandwidth-Efficient Verification in Mobile Edge Speculative Decoding](https://arxiv.org/abs/2611.39994) · HPCA 2027 | 值得读：把投机解码里被浪费的验证带宽变成可回收资源，算法与硬件机制清晰且有真实GPU验证。 | 2026-12-18 |
| 8.48 | [One Million Tokens in 20GB: Calibration-Free 2-Bit SRFT KV-Cache Compression for Looped MoE Inference on Apple Silicon](https://arxiv.org/abs/2611.29092) | 值得读：机制清晰、真实硬件端到端数据扎实，KV压缩与kernel设计可迁移，但强依赖特定架构性质。 | 2026-12-19 |
| 8.1 | [LouisKV: Efficient KV Cache Retrieval for Long Input-Output Sequences](https://proceedings.iclr.cc/paper_files/paper/2026/hash/6b241c515433caae3051266668d808b7-Abstract-Conference.html) · ICLR 2026 | 值得读：机制清晰、真实硬件测量充分，是KV检索方向的实用增量工作 | 2026-12-27 |

## 专题 · Coding Benchmark（2 篇）

| 分数 | 论文 | 一句话 | 达标日期 |
|---|---|---|---|
| 7.5 | [When Code Models Inherit Mistakes: A Counterfactual Study of Error Transfer in LLM-Based Program Repair](https://arxiv.org/abs/2612.37761) | 值得读：给出可复现的反事实错误转移度量，暴露pass/fail评分的盲点，但模型规模小、任务选择受限 | 2026-12-24 |
| 7.55 | [DecompilAI: Training LLM Decompilers on Behaviour, Not Tests](https://arxiv.org/abs/2612.11061) | 值得读：把「行为等价检查」从评测推进到 RL 奖励，并诚实报告污染与奖励不一致，是 coding 评测可靠性的好范例。 | 2026-12-23 |
