# Social Science AutoResearch

一个本地优先、可恢复、可追溯的社会科学研究工作台。把研究问题、文献整理、研究设计、分析与写作草稿串成可检查的流程，并接入逐页阅读和跨论文综述工具。

当前版本 **0.6.1**。离线核心只依赖 Python 3.10+；支持研究流水线、文献阅读、政策图谱、编码整理、主题实验比较、来源核验与 Word 脚注。

## 快速开始

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[test,api,pdf]'
ssresearch run --spec examples/demo/spec.json --work private/demo
ssresearch review --spec examples/demo/spec.json --work private/demo --reviewer researcher
ssresearch run --spec examples/demo/spec.json --work private/demo
ssresearch export --spec examples/demo/spec.json --work private/demo
```

示例数据完全合成。也可在仓库根目录以 `PYTHONPATH=src python -m ssresearch` 运行离线核心，无需安装依赖。Windows 使用 `.venv\Scripts\activate` 激活环境。

## 可以做什么

- 十个分层 Research Skills：研究问题、文献证据、理论、设计、资料、定量、定性、混合研究、写作与评估。
- 事务化检查点、输入与代码版本检测、事件链校验、断点续跑和设计审阅。
- TXT、Markdown、DOCX、部分 WPS 与带文本层的 PDF 导入；保留哈希与文本位置。
- 描述统计、bootstrap 区间、关键词辅助编码与编码员一致性计算。
- 已有阅读知识库的本地搜索、导入、来源标记；七种阅读与格式转换工作流。
- 政策主体、工具、对象和目标图谱；TF-IDF、图邻域、社区与可选稠密向量的混合检索。
- 多跳证据路径、PageRank、社区主题、年度覆盖分析、SVG 图、GraphML/GEXF 与 Neo4j 导出。
- 关系表导入保留方向、正负极性和立场；GTFlow 编码归并建议、确认映射和 Gioia 结构编辑。
- 主题实验评估：多样性、Gini、RBO、Pareto 筛选、主题一一匹配、ARI/NMI 与概率分布比较。
- 为已声明资料生成 SHA-256 来源清单，复查变更和缺失；将显式引用标记转为 Word 原生脚注。
- UIE 数据准备、评测和鉴权 Flask 服务入口；离线迭代建议、版本门禁和回滚。

## 使用自己的阅读资料

```bash
ssresearch reading-assets --root /path/to/reading-project
ssresearch search-reading "人工智能" --root /path/to/reading-project
ssresearch import-reading --root /path/to/reading-project --output private/import --question "这些文献讨论了哪些研究问题？"
ssresearch run --spec private/import/spec-001.json --work private/run-001 --until literature
```

支持 `{paper, knowledge}` 和 `{paper, points}` 两类缓存。来源类型区分原始文档与模型阅读缓存；缓存引用使用导入文本页码，原论文定位可在复核时补充。每个导入批次与运行都有独立记录。

## 启用逐页阅读与综述

```bash
python -m pip install -e '.[legacy-reading]'
# 先在环境中配置相应服务的 API key，不要写进脚本或提交到仓库。
ssresearch legacy-read --profile ai-policy --input /path/to/papers --output private/policy-run --model your-model --allow-network
ssresearch legacy-read --profile markdown-word --input /path/to/review.md --output private/word-run
```

可选 profile：`book`、`literature`、`ai-policy`、`foreign-policy`、`science-knowledge`、`markdown-word`、`review-word`。详见 [阅读工作流](docs/reading-workflows.md)。模型工作流通过 `--allow-network` 显式启用所选服务；每次使用独立的空输出目录保存成果。

## 政策图谱与证据检索

```bash
ssresearch graph build --input examples/policy_graph/corpus.jsonl --output private/policy-demo --community components
ssresearch graph query --graph private/policy-demo/graph.json --question "数字教材与出版质量" --output private/policy-query.json
ssresearch graph path --graph private/policy-demo/graph.json --source 教育部 --target 出版社 --max-hops 2
ssresearch graph analyze --graph private/policy-demo/graph.json --kind evolution
```

关系表与研究制图示例见 [图谱扩展](docs/policy-graph.md#关系表与研究制图)。构建后可直接打开 `private/policy-demo/report.html` 查看实体、社区及原文引用。已有阅读知识库可以通过 `reading-to-graph` 导出后进入同一图谱流程。详见 [输入格式、检索方法和模型选项](docs/policy-graph.md)。

## 编码整理与 Gioia 对齐

```bash
ssresearch coding suggest --input examples/coding/open_codes.jsonl --output private/code-suggestions.json
ssresearch coding apply --input examples/coding/open_codes.jsonl --mapping examples/coding/reviewed_mapping.json --reviewer researcher --output private/normalized-codes
ssresearch coding align --codebook examples/coding/codebook.json --edits examples/coding/alignment.json --reviewer researcher --output private/aligned-codebook
```

建议与应用分开执行。确认映射绑定输入哈希，输出保留原编码、证据、修改记录及前后新码诊断。详见 [编码整理](docs/coding-curation.md)。

## 比较主题模型实验

```bash
ssresearch score-topics examples/topic_evaluation/metrics.json --output private/topic-scores.json
ssresearch compare-topics --left examples/topic_evaluation/left.json --right examples/topic_evaluation/right.json --output private/topic-comparison.json
```

输入主题词、主题规模、排名或候选实验指标，输出多样性、分布集中程度、排名一致性，以及多目标非支配方案与推荐方案。示例指标均为合成值，字段和方法见 [主题实验评估](docs/topic-evaluation.md)。

## 核验资料与生成 Word 脚注

```bash
ssresearch evidence snapshot --input examples/evidence/sources.json --root examples --output private/source-manifest.json
ssresearch evidence verify --manifest private/source-manifest.json --root examples --output private/source-check.json
python examples/docx/make_demo.py --output private/footnote-input.docx
ssresearch docx footnotes --input private/footnote-input.docx --notes examples/docx/notes.json --output private/footnote-output.docx
```

来源清单记录相对路径、字节数和哈希；脚注工具读取提供的注释文本，保留已有脚注和文档内容。两者均离线运行，输出使用新文件。详见 [来源核验与 Word 脚注](docs/evidence-and-docx.md)。

## 运行检查

```bash
python -m pytest -q
python tools/check_release.py .
python tools/build_release.py --output dist
```

发布工具按允许清单收集源码、文档、合成样例与测试，并扫描文件名、凭据模式及本机路径。已完成 **143 项本地测试**、隔离环境安装、打包源码复测和 CLI 示例验证，记录见 [验证清单](docs/verification.json)。仓库另提供 Python 3.10 / 3.13 的 GitHub Actions 配置，远程执行结果以 Actions 页面为准。

## 模型配置

离线研究与图谱词典模式无需 API key。UIE 推理使用本地训练权重；远程图谱抽取与向量化须显式开启网络和资料上传。模型服务配置通过环境变量提供，详见 [政策图谱工作流](docs/policy-graph.md)。

[架构与功能](docs/architecture.md) · [工程实践与演示](PORTFOLIO.md) · [版本说明](docs/release-notes.md) · [贡献指南](CONTRIBUTING.md) · [隐私与报告问题](SECURITY.md)

## License

作者原创部分允许个人非商业使用；商用、再分发需书面授权。必要的第三方版权与许可集中保留于 [NOTICE](NOTICE) 和 [LICENSES](LICENSES)，各组件的许可边界见 [来源说明](THIRD_PARTY_NOTICES.md)。
