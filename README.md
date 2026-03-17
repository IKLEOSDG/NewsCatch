# NewsCatch

一个可配置的爬虫，用来抓取指定人物在指定日期范围内的**英文全文**“讲话/发言/声明/采访稿”等网页文本，并输出为 `JSONL`。

## 安装

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
```

## 快速开始（默认抓取 2026-03）

```powershell
python -m newscatch crawl --month 2026-03 --out .\\data --output-format docx
```

输出示例：
- `.\\data\\2026-03\\docx\\trump\\*.docx`（每篇讲话一个 Word）
- `.\\data\\2026-03\\docx\\vance\\*.docx`
- `.\\data\\2026-03\\index.jsonl`（索引：不含全文，方便检索/去重）

## 重要说明

- “要全文不要节选”：程序会尽量提取网页正文；同时可选保存原始 HTML 作为证据与复核。
- “全英文版本”：支持 `--lang en` 做语言过滤（基于页面元数据/检测，无法 100% 保证）。
- “所有讲话/媒体发言”很难完全覆盖：默认只内置少量**可公开抓取**的来源；你可以在 `sources.yaml` 里增删来源或用 GDELT 做发现式抓取。
 - 请遵守各网站 robots.txt/使用条款，控制抓取频率；本项目默认做了按域名限速与增量去重。

## 常用参数

```powershell
python -m newscatch crawl `
  --month 2026-03 `
  --out .\\data `
  --sources .\\sources.yaml `
  --lang en `
  --strict-lang `
  --output-format docx `
  --save-html
```

## Windows 一键安装（推荐）

```powershell
.\scripts\setup_windows.ps1
```
