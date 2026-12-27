# ForestColl: Throughput-Optimal Collective Communications on Heterogeneous Network Fabrics

> **日期**：2026-12-27 · **分数**：8.85/10（全文深读） · **主题**：Training & Distributed Systems · **发表**：NSDI 2026

[NSDI](https://www.usenix.org/conference/nsdi26/presentation/zhao-liangyu) · [PDF](https://www.usenix.org/system/files/nsdi26-zhao-liangyu.pdf)

## 一句话结论

机制清晰、理论最优且有真实集群端到端数据，是集合通信调度方向值得精读的强工作。

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 9 | 用throughput bottleneck cut定义最优性，二分+maxflow求x*，edge splitting无损去switch，spanning tree packing构造树，机制具体可迁移 |
| 方向契合 | 25% | 9 | 集合通信调度生成，直接服务分布式训练/LLM FSDP，属读者训练系统与网络核心方向 |
| 实验可信 | 20% | 9 | MI250/A100/H100真实集群，MSCCL统一执行排除实现差异，含NCCL/RCCL/TACCL/Blink baseline与FSDP端到端 |
| 新意 | 15% | 8 | 首次给出任意拓扑吞吐最优性刻画与多项式时间最优调度，edge splitting保最优性为实质增量 |

## 要解决的问题

异构网络拓扑（NVSwitch/IB、直连GPU）下集合通信调度难以同时做到吞吐最优、通用与可扩展

## 详细介绍

ForestColl将集合通信调度建模为spanning tree packing：先用throughput bottleneck cut刻画任意拓扑的吞吐最优性，通过二分+maxflow求最优树数与每树带宽；再用edge splitting无损移除switch节点，最后用多项式时间树打包构造最优out-tree，并支持in-network multicast后处理。在MI250、DGX A100/H100上比NCCL/RCCL/TACCL/Blink吞吐高14%~61%，FSDP训练70B+模型迭代时间降20%，1024-GPU调度生成约37分钟。

## 机制要点

- throughput bottleneck cut给出任意拓扑吞吐最优性下界，二分+maxflow精确求解
- edge splitting去switch节点同时保持最优性，优于TACCL/TACOS预设模式
- 多项式时间树打包，1024-GPU调度37分钟生成，MILP方法超时失败

## 实验 / 数据

2-box MI250/A100与128-GPU H100；1GB下比TACCL高61%、比NCCL高32%；FSDP Llama-2-70B迭代时间降20%；1024-GPU生成37min

## 局限

面向吞吐而非延迟，小数据量下NCCL tree更优；离线生成；allreduce最优性仅LP验证未严格证明

## 对读者的启发

把集合通信调度归约为带容量约束的树打包，并用maxflow oracle做最优性判定，是可复用的调度生成范式。

## 元信息

- **作者**：Liangyu Zhao, Saeed Maleki, Yuanhong Wang, Zezhou Wang, Ziyue Yang, Hossein Pourreza, Arvind Krishnamurthy
- **标签**：`collective` `topology` `training`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"url": "https://www.usenix.org/conference/nsdi26/presentation/zhao-liangyu", "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 9.0, "reason": "用throughput bottleneck cut定义最优性，二分+maxflow求x*，edge splitting无损去switch，spanning tree packing构造树，机制具体可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "集合通信调度生成，直接服务分布式训练/LLM FSDP，属读者训练系统与网络核心方向"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "MI250/A100/H100真实集群，MSCCL统一执行排除实现差异，含NCCL/RCCL/TACCL/Blink baseline与FSDP端到端"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "首次给出任意拓扑吞吐最优性刻画与多项式时间最优调度，edge splitting保最优性为实质增量"}], "red_flags": [], "problem": "异构网络拓扑（NVSwitch/IB、直连GPU）下集合通信调度难以同时做到吞吐最优、通用与可扩展", "takeaway": "把集合通信调度归约为带容量约束的树打包，并用maxflow oracle做最优性判定，是可复用的调度生成范式。", "date": "2026-12-27"} -->
