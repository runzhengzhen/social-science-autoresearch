# 政策图谱工作流

政策图谱把文本导入、实体识别、关系证据、社区主题与混合检索接入 `ssresearch graph`。离线词典模式无需额外依赖；示例全部为合成文本。

## 输入与构建

支持 UTF-8 TXT、TXT 目录及 JSONL。JSONL 每行包含 `id`、`text`，可选 `title`、`date`（如 `2026-01-15`）。段落输入使用同一 `doc_id` 与不同 `para_id`。字符位置相对于输入段落，日期用于年度覆盖统计。

```bash
ssresearch graph build --input examples/policy_graph/corpus.jsonl --output private/policy-demo --community components
ssresearch graph query --graph private/policy-demo/graph.json --question "数字教材与出版质量" --output private/policy-query.json
ssresearch graph report --graph private/policy-demo/graph.json --query-result private/policy-query.json --output private/evidence.html
ssresearch graph path --graph private/policy-demo/graph.json --source 教育部 --target 出版社 --max-hops 2
ssresearch graph analyze --graph private/policy-demo/graph.json --kind actors
ssresearch graph analyze --graph private/policy-demo/graph.json --kind tools
ssresearch graph analyze --graph private/policy-demo/graph.json --kind evolution
```

构建输出包括 `graph.json`、`build.json`、`cache.sqlite3` 和可直接打开的 `report.html`。CLI 使用新文件或空目录存放结果，避免覆盖已有研究输出。目录语料的输出应放在输入目录之外。

默认词典识别 actor、tool、target、goal 四类实体。`--lexicon` 接受各类型的词汇数组；`--aliases` 接受按类型组织的别名映射。实体原名和字符位置保留在 mentions 中，别名循环会报错。

## 检索与解释

`--mode vector` 是字符二元/三元 TF-IDF，`local` 为实体邻域，`global` 为社区摘要，`hybrid` 使用 RRF 融合。安装并构建稠密向量后，可通过 `--dense-query` 将稠密通道纳入检索。返回结果包含原文、文档、文本块、字符区间与命中通道。

默认关系 `CO_OCCURS_IN_CHUNK` 表示同块共现；模型关系另存谓词和原文引句。路径保留每条边的方向和证据，路径搜索按无向关联遍历。社区使用加权共现图和 PageRank；`components` 使用连通分量，`auto` 在安装 igraph 时使用 Leiden。年度统计基于文档明确日期，缺失日期单列计数。

## 接入已有阅读与编码

```bash
ssresearch reading-to-graph --root /path/to/reading-project --output private/reading-corpus.jsonl
ssresearch graph build --input private/reading-corpus.jsonl --output private/reading-graph --community components
ssresearch graph import-gtflow --directory /path/to/coding-results --output private/coded-corpus.jsonl
```

阅读转换保留知识点编号、缓存相对路径、内容哈希及 `legacy_model_generated_knowledge` 来源；查询结果继续携带该标记。知识点的字符位置属于缓存内容。GTFlow 编码以 `research_code` 单独入图，原文不匹配的编码和无法解析的证据编号会进入审计结果。

## 可选模型与数据库

```bash
python -m pip install -e '.[graph,embeddings]'
ssresearch graph build --input examples/policy_graph/corpus.jsonl --output private/dense-demo --local-embedding-model /path/to/local/snapshot
ssresearch graph query --graph private/dense-demo/graph.json --question "数字教材" --dense-query --local-embedding-model /path/to/local/snapshot
ssresearch graph export-neo4j --graph private/policy-demo/graph.json --output private/neo4j-export
```

本地 SentenceTransformer 使用完整快照、CPU、离线模式和权重指纹；查询模型须与构建时指纹一致。测试用替身验证向量批处理与检索接线，实际模型运行需要自行安装依赖和准备权重。

远程抽取使用 `--llm-model`，远程向量使用 `--embedding-model`；凭据从 `POLICYGRAPH_API_KEY` 读取，服务地址可用 `POLICYGRAPH_BASE_URL` 配置。两者都必须显式传入 `--allow-network --allow-private-upload` 才会发送资料。远程稠密查询遵循相同开关。

Neo4j 默认只导出 JSON 与 Cypher；实时写入需安装 `.[neo4j]`，配置 `NEO4J_URI`、`NEO4J_USER`、`NEO4J_PASSWORD`，并显式添加 `--apply --allow-network --allow-private-upload`。导入使用快照隔离和 MERGE，保留既有数据库记录。

## 关系表与研究制图

```bash
ssresearch graph import-relations --input examples/policy_graph/relations.csv --output private/relations.jsonl
ssresearch graph build --input private/relations.jsonl --output private/relation-graph --community components
ssresearch graph plot --graph private/relation-graph/graph.json --output private/relation-figures
ssresearch graph export-network --graph private/relation-graph/graph.json --output private/network-files
```

关系表支持 CSV/TSV，必需列为 `id,doc_id,source,source_type,target,target_type,predicate,quote`；可选 `text,title,date,polarity,stance`。两端实体须出现在连续原文引句中。合法谓词为 `USES,GOVERNS,TARGETS,AIMS_AT,ISSUED_BY,REQUIRES,PROHIBITS`；极性为 `+/-`；立场为 `A/B/N/support/oppose/neutral` 或空。自定义编码可先映射为这些列。

导入生成 JSONL 与拒收记录。构建时保留实体、方向、极性、立场和证据；同一实体对的正负关系分别保存。注释变动会使相应抽取缓存失效。图结构使用 schema 2；检索仍可读取旧图。

`plot` 生成四类 SVG（仅生成有数据的图）：关系网络、实体中心性、社区覆盖和年度覆盖；`--top-n 18` 控制网络节点数，可设置 2–60。网络显示最多 45 条边。共现投影用于中心性和社区，提供的方向与立场单独保留。SVG 使用系统字体，支持后续矢量编辑。

`export-network` 生成 `network.graphml` 和 `network.gexf`，供 Gephi 等工具导入。两种格式保留混合有向/无向边、极性、立场及 JSON 证据；GraphML 还包括节点类型与 PageRank。Neo4j 离线 payload 同步保留关系标签。
