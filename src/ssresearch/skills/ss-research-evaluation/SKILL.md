---
name: ss-research-evaluation
description: 研究证据、方法适切性与长程可靠性评测，用于当前 Research Pipeline 的 evaluate 阶段。
metadata:
  version: "1.0"
---

# 研究证据、方法适切性与长程可靠性评测

分别评估引用指向有效性、片段支持、文献真实性、方法适切性、分析可复现性及结论一致性。合成流程测试和模型质量指标分开报告。LLM-as-Judge 仅作有出处的辅助意见；保存与人工判断分歧。RSI 候选离线生成，以同一冻结测试集做回归比较，人工审阅后只激活版本化建议层。

输入契约：run artifacts, frozen cases, optional model judge。

输出契约：contract checks, human review requirements, benchmark limitations。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
