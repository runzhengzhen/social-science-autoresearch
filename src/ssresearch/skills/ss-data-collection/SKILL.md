---
name: ss-data-collection
description: 研究资料采集、导入与出处登记，用于当前 Research Pipeline 的 collect 阶段。
metadata:
  version: "1.0"
---

# 研究资料采集、导入与出处登记

只处理当前研究明确声明的数据。对采集渠道、许可、时间、版本、脱敏策略和样本单位建立记录；导入失败应报告，不能静默替换或生成缺失数据。默认只本地导入，不启用浏览器抓取或账号自动化。网络采集需单独配置和站点许可。

输入契约：approved design and declared source paths。

输出契约：collection manifest and evidence hashes。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
