# 编码整理与 Gioia 对齐

从本地 GTFlow 工作流中提取的离线整理模块，支持已有开放编码与代码本；无需模型依赖或联网。

## 生成归并建议

```bash
ssresearch coding suggest --input examples/coding/open_codes.jsonl --output private/suggestions.json --threshold 0.82
```

输入可为 JSON 数组或 JSONL，每条需要唯一 `seg_id` 和 `initial_codes` 数组；每个编码至少有非空 `code`。其他字段（原文片段、定义、标注者等）随记录保留。

建议按频次选择锚点，以 NFKC、大小写和标点规范化后的字符相似度比较，输出所有原标签频数和候选映射；研究者确认后再通过 `apply` 应用。阈值范围 `(0,1]`；候选基于字符相似度，确认语义时需结合否定词和上下文。

## 应用确认映射

```bash
ssresearch coding apply --input examples/coding/open_codes.jsonl --mapping examples/coding/reviewed_mapping.json --reviewer researcher --output private/normalized
```

映射文件含 `input_sha256` 和 `mapping`（原标签到确认标签）。哈希与输入原始字节一致后才应用；支持传递映射，拒绝循环、未知原标签和空目标。示例文件提供可直接运行的合成确认映射。

输出 `open_codes.jsonl` 和 `audit.json`。原记录和每个证据片段保留，改名编码增加 `original_code`；审计记录逐次改名、审阅者、输入/确认文件/输出哈希，以及前后新码曲线和窗口统计。统计是编码过程诊断，依赖输入记录顺序。

## 编辑 Gioia 结构

```bash
ssresearch coding align --codebook examples/coding/codebook.json --edits examples/coding/alignment.json --reviewer researcher --output private/gioia
```

代码本含 `entries`，每个条目有唯一 `code`，可带 `definition,aliases,positive_examples` 等字段。编辑文件包含绑定代码本的 `input_sha256` 与 `rows`；每行包括 `old_code,code,second_order_theme,aggregate_dimension`，可选 `definition`。

每个原编码必须在编辑行中恰好出现一次，新编码名必须唯一；没有完整覆盖或发生冲突会停止。每行将一个编码放入一个二阶主题和一个聚合维度，同一二阶主题的聚合维度须保持一致；这属于单主归属编辑视图。原字段和示例保留，重建主题/维度映射。多重归属的代码本应先明确本次编辑的主归属再使用该视图。

所有应用结果写入独立空目录，已有结果不会覆盖；输入文件不修改。
