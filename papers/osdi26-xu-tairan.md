# BatchGen: An Architecture for Scalable and Efficient Batch Inference

> **日期**：2026-12-26 · **分数**：8.65/10（全文深读） · **主题**：LLM Serving & Inference · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/xu-tairan) · [PDF](https://www.usenix.org/system/files/osdi26-xu-tairan.pdf)

## 一句话结论

值得精读：机制清晰、真实集群测量充分，是批量推理调度的重要系统设计参考。

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 8.5 | 序列协程抽象（yield/combine/partition/migrate）在模块边界切分执行，机制具体且可迁移 |
| 方向契合 | 25% | 9 | 正中LLM serving核心：MoE批调度、长尾straggler、KV offload与集群级调度 |
| 实验可信 | 20% | 9 | 128×H20/H200真实集群，对比vLLM/SGLang/TensorRT-LLM，含BatchGen*消融与开销表 |
| 新意 | 15% | 8 | 将事件驱动协程范式引入推理引擎，相对静态绑定/PD分离是实质增量 |

## 要解决的问题

批量推理中MoE专家级batch过小与长尾序列straggler导致GPU利用率低、BCT长

## 详细介绍

论文提出序列协程计算模型，把每条序列建模为可在模块边界yield/combine/partition/migrate的事件驱动协程，运行时据此动态放大MoE专家batch、切分长尾序列并跨GPU迁移负载。在128 GPU集群上BCT降低最高2.3×，内存受限A5000上比最强offload基线快9.6×，并已开源部署。

## 机制要点

- 序列协程四原语yield/combine/partition/migrate，模块边界为yield点
- host内存作统一KV/参数存储，两页懒分配KV策略提升并发
- ONREFILLNODE/ONLONGTAIL回调处理长尾，PARTITION用TP加速straggler
- 基于roofline+DAG关键路径的静态调度计划自动搜索

## 实验 / 数据

128×H20上10K请求BCT降1.71-2.3×；PD分离最优配置仍慢2.2×；A5000单卡GSM8K 1.7h vs MoE-Lightning 7.3h；协程开销<5µs

## 局限

仅支持Transformer MoE；decode阶段常处best-effort未饱和；PARTITION触发需5-10s重配置

## 对读者的启发

把序列状态做成可暂停/迁移的协程，用模块边界yield换取专家级大batch与负载均衡，可迁移到其他稀疏/异构推理系统

## 元信息

- **作者**：Tairan Xu, Leyang Xue, Zhan Lu, Jinfu Deng, Hongyang Xiao, Yinsicheng Jiang, Congjie He, Matej Sandor, Le Xu, Luo Mai
- **标签**：`batch-inference` `scheduling` `coroutine` `cluster`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"url": "https://www.usenix.org/conference/osdi26/presentation/xu-tairan", "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 8.5, "reason": "序列协程抽象（yield/combine/partition/migrate）在模块边界切分执行，机制具体且可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "正中LLM serving核心：MoE批调度、长尾straggler、KV offload与集群级调度"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "128×H20/H200真实集群，对比vLLM/SGLang/TensorRT-LLM，含BatchGen*消融与开销表"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "将事件驱动协程范式引入推理引擎，相对静态绑定/PD分离是实质增量"}], "red_flags": [], "problem": "批量推理中MoE专家级batch过小与长尾序列straggler导致GPU利用率低、BCT长", "takeaway": "把序列状态做成可暂停/迁移的协程，用模块边界yield换取专家级大batch与负载均衡，可迁移到其他稀疏/异构推理系统", "date": "2026-12-26"} -->
