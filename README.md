# sci-pdf-parse — 文献文档解析 Skill

把科学/技术论文 PDF 解析成**结构化、可溯源**的结果：按多栏阅读顺序提取全文、
还原表格（含合并单元格与跨页续表）、保真公式与希腊字母、识别章节层级与参考文献、
剔除页眉页脚与脚注、并对**扫描件**（无文字层）走显式 OCR / 诚实降级路线。

> Turn a research PDF into structured, provenance-carrying JSON by *modelling the
> layout first*, then extracting — so reading order, tables and formulas are right,
> and every claim traces back to a page + bounding box.

## 一句话区别

论文 PDF 是"为排版而印"的：直接 `get_text()` 会把双栏串成一行、把页眉混进正文、
把 `measure-`/`ments` 拆开。本 Skill 先建布局模型（分栏、跨栏元素），再按**人读的
顺序**产出结构化结果。

## 快速开始

```bash
# 依赖：Python ≥ 3.9 + PyMuPDF
pip install pymupdf

# 解析一个 PDF
python scripts/sci_pdf_parser.py paper.pdf -o result.json

# 评测器 / 用例模式：读 case.json，写 result.json
python scripts/run_case.py --case /input/case.json --out /app/output/result.json

# 在自带演示语料上复现"naive vs skill"对比
python tests/make_demo_pdf.py
python scripts/sci_pdf_parser.py demo/demo.pdf -o demo/result.json
python tests/baseline_naive.py demo/demo.pdf -o demo/naive.json
python scripts/verify_against_truth.py demo/result.json demo/verification_spec.json
```

## 目录

```
SKILL.md                     Skill 本体（用途 / 触发 / 调用 / 输入输出 / 异常）
scripts/
  sci_pdf_parser.py          解析引擎（+ CLI）
  run_case.py                评测器入口：case.json -> result.json
  locate.py                  证据定位：问题 -> 带页码/坐标的原文段落（问答与核验）
  verify_against_truth.py    用真值给结果打分（可核验）
examples/
  minimal-example.md         最小调用示例（输入 / 命令 / 示意输出，标注为示例）
tests/
  make_demo_pdf.py           生成演示语料（覆盖所有难点）
  baseline_naive.py          朴素基线（get_text），用于量化增益
demo/
  verification_spec.json     真值探针 + 权重
  result.json / naive.json   两种结果（由脚本生成的样例输出）
  report_*.json              两种结果的评分
  （demo.pdf 与对比图不在包内，由脚本运行时生成 —— 保持纯文本）
references/
  output_schema.md           输出字段参考
  evaluation.md              方法、指标、可复现数字
  troubleshooting.md         失败模式、限制、OCR 安装
```

## 效果（自带语料，可复现）

| 检查 | 朴素 `get_text()` | 本 Skill |
|---|---|---|
| 阅读顺序 | 0.62 | **1.00** |
| 反断词 | 0.88 | **1.00** |
| 页眉页脚剔除 | 0.00 | **1.00** |
| 字符保真 | 1.00 | **1.00** |
| 跨页表格合并 | 0.00 | **1.00** |
| 章节层级 | 0.00 | **1.00** |
| **总分** | **0.45** | **1.00** |

## 依赖

- 必需：Python ≥ 3.9，PyMuPDF（`pymupdf` ≥ 1.24）。
- 可选：`pytesseract` + Pillow + Tesseract 二进制（用于扫描件 OCR）。

## 诚实边界

- 仅按结构定位图表，**不解读图像内容**（题目要求"按结构元素识别"）。
- 1–2 栏版面稳健；3 栏以上或复杂多面板页为尽力而为，并在 `uncertainties` 标注。
- 扫描件在无 OCR 时报 `needs_ocr`，**绝不编造**内容。

## 许可与来源

合成演示语料由本仓库脚本生成（`tests/make_demo_pdf.py`），无第三方数据。
解析引擎基于 PyMuPDF（AGPL）构建。
