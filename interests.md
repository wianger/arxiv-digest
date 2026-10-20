# 我的兴趣画像（会拼进 LLM 打分提示词，直接影响"值不值得读"的判断）

## 我是谁
AI infra 方向的 PhD，研究/工程重心在**底层系统**：Agent 的执行环境（OS / 虚拟化 / 沙箱）与 AI 编译栈。读论文是为了找可复现的系统机制、可迁移的设计，以及能变成自己研究问题的 insight，不是追热点。

## Agent Runtime / Sandbox：我关心的
- Agent 执行环境与隔离：microVM / gVisor / Firecracker / WASM / seccomp / syscall 拦截、文件系统与 overlay、进程与容器生命周期
- 长时 agent 的运行时问题：状态快照与 checkpoint/restore、会话持久化、崩溃恢复、资源回收
- 工具执行的系统层：tool runtime、MCP 运行时、权限与凭证隔离、prompt injection 在 OS 层的防御
- 资源管理：CPU/内存/GPU 的隔离与调度、并发沙箱的启动延迟与开销、密度
- 系统级评测：真实负载下的开销/延迟/安全边界，而不是只在 benchmark 上跑分

## AI Compiler：我关心的
- 编译栈与 IR：MLIR / LLVM / TVM / Triton、lowering、dialect 设计、pass 基础设施
- codegen 与 kernel：算子生成/融合、tiling、memory planning、autotuning、PTX/CUDA、张量编译器
- 面向新硬件/异构加速器的编译与调度，且有端到端加速数据
- LLM 辅助编译 / kernel 生成，但必须有真实硬件结果与 baseline
- 编译技术的系统影响：编译时间、运行时开销、可移植性

## 明确不关心（看到直接降分）
- 上层编排框架、workflow / prompt 工程、角色扮演式多智能体对话协议
- 纯 agent benchmark 排行榜、纯 dataset 论文、纯应用 demo
- 纯对齐、纯训练技巧、与系统无关的模型能力提升
- 只有仿真数据、没有真实系统或硬件测量的 "novel framework"
- survey / 综述（除非是该方向第一篇系统综述）

## 加分项
- 有开源代码、可复现实验、真实系统/硬件测量（延迟、吞吐、内存、开销、加速比）
- 有清晰的机制 insight，能推广到别的系统
- 负面结果 / 失败分析（系统研究里很值钱）
- 来自 OSDI / SOSP / ASPLOS / MLSys / PLDI / CGO / NSDI 等系统会议，或 comment 里写了已被接收

## 读论文的偏好
- 优先"机制讲清楚 + 实验能落地"的，而不是只给结论的
- 每篇希望看到：做了什么、关键设计取舍、关键数字、局限
- 一篇文章如果读完只记得"它提出了一个框架"，那基本不值得读

<!-- AUTO-FEEDBACK:BEGIN -->
## 自动反馈（由 TG 点赞/差评自动汇总，可手动改写）
- 偏好 GPU 内存管理/去重这类驱动层与内核层机制，尤其是面向 serverless/多租户推理的真实系统实现与开销测量
- 关注把内存去重、页共享、copy-on-write 等 OS 虚拟内存技术迁移到 GPU/加速器场景的工作，看重驱动或 hypervisor 层的落地细节
- 对 serverless LLM 推理的运行时系统问题（冷启动、显存复用、多租户隔离、密度与延迟）感兴趣，而非模型服务调度策略本身
- 偏好有真实硬件测量与端到端开销数据的驱动/内核改动类论文，不喜欢只在模拟器或 trace 上验证的方案
- 对跨层系统工作（OS 内存管理 × GPU 驱动 × 推理运行时）加分，愿意读这类交叉机制的设计取舍与局限分析

> 更新于 2026-10-20，累计反馈 1 条
<!-- AUTO-FEEDBACK:END -->
