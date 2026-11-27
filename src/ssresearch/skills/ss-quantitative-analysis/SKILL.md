---
name: ss-quantitative-analysis
description: 社会科学定量分析与描述统计，用于当前 Research Pipeline 的 quantitative 阶段。
metadata:
  version: "1.0"
---

# 社会科学定量分析与描述统计

核验列类型、缺失、异常值、样本单位和权重；记录随机种子和分析脚本。当前内置计算均值、标准差、中位数与 iid bootstrap 均值区间；聚类、时间序列和复杂抽样需另行建模。效应识别、模型诊断、多重比较与稳健性分析不能由描述统计替代。

输入契约：CSV and declared numeric columns。

输出契约：summary statistics, missing counts, seed, assumptions。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
