---
name: ss-research-question
description: 社会科学研究问题生成与范围界定，用于当前 Research Pipeline 的 question 阶段。
metadata:
  version: "1.0"
---

# 社会科学研究问题生成与范围界定

把宽泛主题转为研究对象、构念、时间和情境明确的问题。区分描述、解释和因果问题；检查资料可获得性，列出替代解释与可证伪条件。当前程序仅保存用户的问题与待决事项，不将模板输出视为已完成的学术论证。

输入契约：question, scope。

输出契约：question, researcher_decisions_required。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
