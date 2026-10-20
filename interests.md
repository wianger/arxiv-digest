# 我的兴趣画像（会被拼进 LLM 打分提示词，直接影响"最值得读"的判断）

## 我在做什么
- 一线 AI 系统工程 / 研究，关注 **Agent Infra** 和 **AI Compiler** 两个方向。
- 判断一篇论文的标准：能不能落到工程实践、能不能改我的系统设计、有没有可复现的真实收益（延迟/成本/吞吐/正确率）。

## Agent Infra：我关心的
- Agent harness / runtime 的架构：上下文管理、工具调用协议、记忆、沙箱、状态恢复
- 长时任务的可靠性与评测（长程 agent、computer-use、environment synthesis）
- 推理侧工程：KV cache / prefix caching / 调度 / 多 agent 通信
- 我**不太关心**：纯 prompt 技巧、只有 benchmark 排名没有系统分析的 agent 论文、通用 chatbot 应用

## AI Compiler：我关心的
- 编译栈/IR 层面的真问题：MLIR、Triton、TVM、polyhedral、自动并行、算子融合
- 面向新硬件的 codegen / auto-tuning / kernel 生成，且有端到端性能数据
- LLM 用于编译（kernel 生成、pass 设计）但必须有真实硬件上的加速结果
- 我**不太关心**：只改图优化没有系统收益、纯 DSL 语法糖、只用仿真数据的新硬件论文

## 加分项
- 有开源代码、有真实系统/硬件指标、有清晰的 motivating insight
- 作者所在团队有长期积累（可复现）
- 结论对工程选型有直接指导（该不该换架构/换 kernel 方案）

## 减分项
- 摘要里全是 "we propose a novel framework" 但实验只有 toy benchmark
- survey / 综述（除非领域第一次出现系统综述）
- 纯 incremental：换模型 / 换数据集 / 刷一个点
