# 我的兴趣画像（会拼进 LLM 打分提示词，直接影响"值不值得读"的判断）

## 我是谁
AI infra 方向的 PhD，关注**整个 AI 基础设施栈**：从 GPU/加速器与体系结构，到推理/训练系统、编译器与内核、agent 运行时与沙箱、存储与网络。读论文是为了找可复现的系统机制、可迁移的设计，以及能变成自己研究问题的 insight，不是追热点。判断标准始终是"系统机制是否讲清楚 + 是否有真实硬件/真实负载的测量"。

## 我关心的方向（按优先级）

### 1. 推理 / 服务系统
- LLM serving：continuous batching、KV cache 管理（PagedAttention/前缀缓存/KV 卸载）、prefill/decode 分离、speculative decoding、MoE 推理、长上下文推理
- 调度与 SLO：请求路由、批调度、多租户隔离、尾延迟/吞吐权衡、推理集群与弹性伸缩
- 端侧/异构推理：GPU-NPU 协同、边缘推理运行时、量化/低比特推理

### 2. 训练 / 分布式系统
- 分布式训练：数据/张量/流水线/专家并行、all-reduce 与集合通信、通信-计算重叠、RDMA/网络拓扑
- 训练基础设施：容错与弹性训练、checkpoint、参数服务器、RLHF/RL 训练系统、MoE 训练
- 大规模集群运维：调度器、抢占、资源利用率、故障恢复

### 3. 编译器 / Kernel
- 编译栈与 IR：MLIR / LLVM / TVM / Triton / TileLang、lowering、dialect、pass 基础设施
- codegen 与 kernel：算子生成/融合、tiling、memory planning、autotuning、PTX/CUDA、张量编译器
- 面向新硬件/异构加速器的编译，且有端到端加速数据；LLM 辅助 kernel 生成也看，但必须有真实硬件结果与 baseline

### 4. Agent 运行时 / 沙箱 / Serverless
- 隔离与执行环境：microVM / gVisor / Firecracker / WASM / seccomp、文件系统、进程与容器生命周期
- 长时 agent 的运行时：快照/checkpoint-restore、会话持久化、崩溃恢复、资源回收
- 工具执行与安全：tool runtime、权限与凭证隔离、prompt injection 的 OS 层防御、TEE/confidential computing

### 5. GPU / 加速器 / 硬件系统
- GPU 体系结构：HBM/显存管理、tensor core、SM 调度、GPU 共享/MIG、NVLink/PCIe/CXL
- 新加速器：NPU/TPU/ASIC/FPGA、chiplet、存内计算、wafer-scale、异构计算
- 软硬件协同：roofline 分析、memory bandwidth 优化、硬件感知的运行时/编译器

### 6. 存储 / 网络 / 数据基础设施
- 存储：GPU Direct Storage、checkpoint 存储、SSD/NVMe、分层存储、KV store、数据集加载
- 网络：RDMA、数据中心网络、拥塞控制、集合通信、内存解耦（CXL/memory disaggregation）

## 明确不关心（看到直接降分）
- 上层编排框架、workflow / prompt 工程、角色扮演式多智能体对话协议
- 纯 agent benchmark 排行榜、纯 dataset 论文、纯应用 demo
- 纯对齐、纯训练技巧、与系统无关的模型能力提升
- 只有仿真数据、没有真实系统或硬件测量的 "novel framework"
- survey / 综述（除非是该方向第一篇系统综述）

## 加分项
- 有开源代码、可复现实验、真实系统/硬件测量（延迟、吞吐、内存、开销、加速比、能耗）
- 有清晰的机制 insight，能推广到别的系统
- 负面结果 / 失败分析（系统研究里很值钱）
- 来自 OSDI / SOSP / ASPLOS / MLSys / NSDI / PLDI / CGO / ATC / SC / EuroSys 等系统会议，或 comment 里写了已被接收

## 读论文的偏好
- 优先"机制讲清楚 + 实验能落地"的，而不是只给结论的
- 每篇希望看到：做了什么、关键设计取舍、关键数字、局限
- 一篇文章如果读完只记得"它提出了一个框架"，那基本不值得读
