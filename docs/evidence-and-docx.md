# 来源核验与 Word 原生脚注

两个工具均使用 Python 标准库，离线运行。输入文件保留，输出使用新文件；遇到已有文件或符号链接会停止。

## 冻结已声明资料

```bash
ssresearch evidence snapshot --input examples/evidence/sources.json --root examples --output private/source-manifest.json
ssresearch evidence verify --manifest private/source-manifest.json --root examples --output private/source-check.json
```

输入为包含 `sources` 数组的 JSON。每项需要唯一 `id` 与相对于 `--root` 的 `path`，可选 `title`、`kind`、`date`。路径使用规范化的相对路径，同一文件在一份清单中登记一次。最多 10000 项、每个文件最多 64 MB。

快照记录每个文件的字节数和 SHA-256，以及输入的来源元数据。核验返回 `passed` 或 `changed`，逐项列出文件变化或缺失。命令成功时退出码为 0，发现变化时为 1，输入或运行错误为 2。核验范围是清单中声明的文件；书目与来源真实性沿用研究者的复核流程。

## 生成 Word 原生脚注

```bash
python examples/docx/make_demo.py --output private/footnote-input.docx
ssresearch docx footnotes --input private/footnote-input.docx --notes examples/docx/notes.json --output private/footnote-output.docx
```

在正文放置 `[[cite:source-a]]` 这样的显式标记，并在 JSON 的 `notes` 数组中提供 `{"id":"source-a","text":"注释文本"}`。同一 ID 可多次引用，每次生成独立脚注编号；工具按正文出现顺序添加脚注，延续已有编号。

标记可以跨越同一段落内相邻的普通文本片段；标记两侧的格式、已有脚注、图片及其他未修改的包成员保留。Word 的域、超链接或修订结构构成文本边界，标记应完整放在这些结构之外。未匹配的标记、未使用的注释或已有脚注关系冲突会停止写入。

工具接受 UTF-8 XML 的标准 Word OOXML 包，检查包成员路径、体积和重复名称，拒绝 XML 实体声明和数字签名包。输入压缩包上限 32 MB、展开包上限 64 MB；注释 JSON 最多 2 MB。脚注文字按提供内容写入，引用内容和页码由使用者确认。
