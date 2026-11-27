# Reading workflows

`legacy-read` 将原先独立的阅读工具迁移为同一命令入口。原算法和领域提示词保持可查，输入、输出、模型和凭据采用运行配置。

- `book`：逐页提取书籍知识点，生成阶段总结与最终总结。输入一个 PDF，使用 `OPENAI_API_KEY`。
- `literature`：逐篇论文提取与缓存要点，压缩单篇摘要，再生成跨论文综述。输入目录，使用 `ANTHROPIC_API_KEY`。
- `ai-policy`：中文学术出版 AI 政策论文的逐页提取、单篇总结和跨篇分析。使用 `DEEPSEEK_API_KEY`。
- `foreign-policy`：外文政策论文处理、长文跳过清单、并发处理、分组汇总与最终合并。使用 `DEEPSEEK_API_KEY`。
- `science-knowledge`：科学知识生产主题的单篇与跨篇分析。使用 `DEEPSEEK_API_KEY`。
- `markdown-word`、`review-word`：本地 Markdown 转 Word；不调用模型。

模型 profile 均要求 `--model` 和 `--allow-network`；可用 `--base-url` 指定兼容端点，仅接受 HTTPS 或回环 HTTP。不要将密钥放进 URL。客户端凭据从环境变量读取，不进入发布包。

每次调用使用输入目录之外的空输出目录。新目录中保留知识点和结果。此迁移版没有清空旧结果的逻辑；完整文献读取仍需自行确认数据使用权限。新建工作目录后，可用核心的 `import-reading` 将结果接入带检查点的研究流程。

来源、修改范围及必要许可证见根目录 NOTICE。可选 PDF 读取依赖有独立许可。
