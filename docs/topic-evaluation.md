# 主题实验评估

从本地主题研究流程中提取的通用评估工具，通过 `ssresearch score-topics` 运行；无需安装主题模型、读取研究数据或联网。

```bash
ssresearch score-topics examples/topic_evaluation/metrics.json --output private/topic-scores.json
```

输入字段见合成样例：

- `topics`：各主题的词汇排名，`top_n` 控制截取深度。多样性为不重复词汇数除以实际截取词汇总数。
- `topic_sizes`：非负的主题文档数；Gini 衡量规模集中程度，全零返回零。
- `rankings`：多个排名对，每个排名内词汇唯一；RBO 使用 `persistence`（默认 0.9），表示对靠前排名的重视程度。空排名对返回零。
- `candidates` 和 `objectives`：候选实验指标及各指标方向（`maximize` 或 `minimize`）。先保留 Pareto 前沿，再对前沿指标做 min-max 归一，以等权欧氏距离选择最接近理想点的方案；并列时保留输入顺序。

这些指标服务于实验诊断和方案比较。选择何种指标及方向由具体研究设计决定；此命令评估已有输出，不执行 BERTopic 训练。

## 比较两个主题运行

```bash
ssresearch compare-topics --left examples/topic_evaluation/left.json --right examples/topic_evaluation/right.json --output private/comparison.json
```

每个文件含 `topics` 数组，各主题提供唯一字符串 `id`、有序且不重复的 `terms` 和数值向量 `centroid`。程序按 RBO（0.35）、词集 Jaccard（0.15）、质心余弦（0.50）加权，使用矩形 Hungarian 分配求最大权重一一匹配。返回逐对指标、匹配均值和覆盖率；主题数可以不同。

可选 `document_ids`、`labels`、`probabilities`。两次运行的文档 ID 集合必须一致，顺序可以不同；概率列顺序须与各自 `topics` 一致。文档标签输出 ARI 与算术归一化 NMI。概率比较先按文档 ID 和匹配主题对齐，再对保留概率归一，计算余弦和以 bit 计量的 Jensen–Shannon 散度。结果同时报告保留概率质量；匹配主题概率全零的文档单独计数，不生成均匀分布替代。

该命令比较已有运行输出；不加载或重训 BERTopic。主题质心须来自同一嵌入空间。重复 ID、维度不匹配、NaN/负概率等输入会停止。基础比较使用标准库，不增加模型依赖。
