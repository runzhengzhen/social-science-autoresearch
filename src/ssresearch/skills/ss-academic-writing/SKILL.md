---
name: ss-academic-writing
description: 可追溯的学术写作与研究草稿生成，用于当前 Research Pipeline 的 write 阶段。
metadata:
  version: "1.0"
---

# 可追溯的学术写作与研究草稿生成

区分原始引文、转述、推论与建议。每条实质论断指向可核验片段；文献中出现某结论不等于本研究已证实。草稿说明方法、限制和待审事项，不生成不存在的引用、数据或结果。当前内置导出是证据摘录与分析摘要；可显式调用 model-draft 形成模型建议稿，仍需专家审阅。

输入契约：question, design, evidence, computed outputs。

输出契约：working draft, cited claims, limitations。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
