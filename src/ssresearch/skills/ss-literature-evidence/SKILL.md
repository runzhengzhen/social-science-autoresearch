---
name: ss-literature-evidence
description: 社会科学文献检索、筛选与证据定位，用于当前 Research Pipeline 的 literature 阶段。
metadata:
  version: "1.0"
---

# 社会科学文献检索、筛选与证据定位

先明确检索库、查询式、纳排标准和检索日期；保存筛选日志。CLI search 仅在显式启用网络时查询 Crossref 元数据。工作流默认导入声明的本地文献，保存文件哈希、页码与字符区间。元数据登记、本地文本存在、全文支持和研究真实性是不同证据层级；综述须标识尚未检索的数据库。

输入契约：local sources or explicit public metadata query。

输出契约：sources, chunks, search_log。所有输出保留阶段 ID、Skill 版本及证据定位；不能满足契约时保存失败状态并报告，不填造结果。
