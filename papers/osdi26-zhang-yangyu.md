# MoonBright: A GPU Memory Allocator with Device-Side Page Table Materialization and Deferred TLB Coherence

> **日期**：2026-12-28 · **分数**：8.85/10（全文深读） · **主题**：GPU & Accelerator Systems · **发表**：OSDI 2026

[OSDI](https://www.usenix.org/conference/osdi26/presentation/zhang-yangyu) · [PDF](https://www.usenix.org/system/files/osdi26-zhang-yangyu.pdf)

## 一句话结论

值得精读：机制清晰、真实多GPU测量充分，是GPU虚拟内存控制面重构的扎实系统工作

## 评分细则

| 分项 | 权重 | 分数 | 依据 |
| --- | --- | --- | --- |
| 系统机制 | 40% | 9 | gPGT线性化视图+pte_pop并行PTE填充+Always-Fresh VA免TLB shootdown，机制具体可迁移 |
| 方向契合 | 25% | 9 | GPU显存管理/MMU/TLB属读者GPU体系结构与推理系统核心方向 |
| 实验可信 | 20% | 9 | A100/H100/MI210真实测量，2GB映射36ms→14µs，1013用例，对比vAttention/vLLM/GMLake |
| 新意 | 15% | 8 | 首个商品GPU设备侧页表物化+延迟TLB一致性协议，相对VMM/GMLake是实质增量 |

## 要解决的问题

GPU显存分配受CPU串行控制路径与TLB shootdown拖累，导致映射延迟高、内存池碎片化

## 详细介绍

MoonBright把GPU页表构造从CPU驱动搬到设备端：通过bootstrap将多级页表映射为线性gPGT视图，用并行kernel pte_pop按HBM带宽填充PTE；并以Always-Fresh虚拟地址策略保证新映射无陈旧同址TLB项，从而在常见路径跳过TLB shootdown，仅在VA回收时批量flush。实测2GB映射从36ms降至14µs，LLM前缀缓存TTFT最高降8.2×，训练内存效率从57.6%提至97.7%。

## 机制要点

- bootstrap把硬件多级页表映射为线性gPGT数组，CPU/GPU均可算术索引PTE
- pte_pop并行kernel融合PTE编码与写入，映射延迟降至微秒级
- Always-Fresh VA+epoch批量flush，把全局shootdown变为罕见事件
- 发现NVIDIA 32MB TLB预取悬崖与512MB GSP分配悬崖并给出对齐/拆分策略

## 实验 / 数据

A100/H100/MI210；2GB映射36ms→14µs(>2500×)，4GPU 180ms→14µs；1013用例平均降76.5%；Llama-2-7B前缀缓存TTFT降8.2×；beam search吞吐2.5-3.6×

## 局限

需修改开源GPU驱动内核模块；暴露页表给设备代码，多租户安全未解决；依赖VA空间与32MB对齐

## 对读者的启发

把控制面元数据更新改造成设备端数据并行kernel，并用地址空间隔离替代同步，是可迁移的通用思路

## 元信息

- **作者**：Yangyu Zhang, Lei Chen, Chunwei Xia, Shuaijiang Li, Shuoming Zhang, Zhicheng Li, Qianqi Sun, Jiawei Xiao, Ruiyuan Xu, Ao Chen, Guangli Li, Xiaobing Feng, Huimin Cui, Chenxi Wang, Jiacheng Zhao
- **标签**：`gpu-memory` `page-table` `tlb` `allocator`

---

> 由 arxiv-digest 自动生成 · 返回 [论文库索引](index.md)

<!-- arxiv-digest:card {"url": "https://www.usenix.org/conference/osdi26/presentation/zhang-yangyu", "rubric": [{"key": "mechanism", "label": "系统机制", "short": "机制", "weight": 0.4, "score": 9.0, "reason": "gPGT线性化视图+pte_pop并行PTE填充+Always-Fresh VA免TLB shootdown，机制具体可迁移"}, {"key": "fit", "label": "方向契合", "short": "契合", "weight": 0.25, "score": 9.0, "reason": "GPU显存管理/MMU/TLB属读者GPU体系结构与推理系统核心方向"}, {"key": "experiments", "label": "实验可信", "short": "实验", "weight": 0.2, "score": 9.0, "reason": "A100/H100/MI210真实测量，2GB映射36ms→14µs，1013用例，对比vAttention/vLLM/GMLake"}, {"key": "novelty", "label": "新意", "short": "新意", "weight": 0.15, "score": 8.0, "reason": "首个商品GPU设备侧页表物化+延迟TLB一致性协议，相对VMM/GMLake是实质增量"}], "red_flags": [], "problem": "GPU显存分配受CPU串行控制路径与TLB shootdown拖累，导致映射延迟高、内存池碎片化", "takeaway": "把控制面元数据更新改造成设备端数据并行kernel，并用地址空间隔离替代同步，是可迁移的通用思路", "date": "2026-12-28"} -->
