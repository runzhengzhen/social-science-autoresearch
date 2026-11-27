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
