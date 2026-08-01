# LangGraph Excel Data Analysis Agent

一个基于 Flask + LangGraph + ECharts 的 Excel 数据分析 Web 应用，支持上传 Excel 文件后自动完成数据摘要、AI 驱动的分析报告生成、图表可视化，以及 PDF 导出。

## 项目简介

本项目可以帮助用户快速完成以下流程：

- 上传 `.xlsx` / `.xls` Excel 文件
- 自动读取表格结构与字段类型
- 生成数据摘要（行数、字段、数值字段、统计信息等）
- 调用大模型生成结构化分析报告
- 根据分析结论生成多张可视化图表
- 在前端展示报告与图表，并支持打印/导出 PDF

## 项目效果展示

下面是系统运行后的页面效果展示：

![项目运行效果](output/image.jpeg)

## 技术栈

- Python 3.x
- Flask
- LangGraph
- pandas
- openpyxl
- ECharts
- Bootstrap
- Pytest

## 项目结构

```text
.
├── app.py                  # 主应用与分析流程
├── main.py                 # 入口脚本
├── requirements.txt        # 项目依赖
├── templates/
│   └── index.html          # 前端页面
├── static/
├── output/
│   └── report.md           # 导出报告输出目录
├── tests/
│   └── test_app.py         # 回归测试
└── .env                    # 环境变量配置（本地使用）
```

## 功能特性

### 1. Excel 上传分析

支持直接上传 Excel 文件，自动解析 Sheet 内容并进入数据分析流程。

### 2. 数据摘要

自动提取：

- 总行数
- 字段列表
- 数值字段
- 描述性统计信息
- 常见类别分布

### 3. AI 驱动分析报告

通过配置 API Key 和 Base URL，可让系统调用大模型生成专业中文分析报告。

### 4. 图表可视化

基于 ECharts 进行数据可视化，图表会根据分析报告中的关键结论做更贴近业务判断的绘制。

### 5. PDF 导出

前端页面支持将分析报告和图表导出为 PDF。

## 环境要求

- Python 3.10+
- pip
- 可用的 AI 服务凭证（OpenAI / DeepSeek 兼容接口）

## 本地运行

### 1. 克隆项目

```bash
git clone https://github.com/yourname/your-repository.git
cd your-repository
```

### 2. 创建虚拟环境

```bash
python -m venv .venv
source .venv/bin/activate
```

Windows PowerShell 示例：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. 安装依赖

```bash
pip install -r requirements.txt
```

### 4. 配置环境变量

项目支持从 `.env` 文件读取配置，示例如下：

```env
OPENAI_API_KEY=your_api_key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o-mini
```

如果你使用的是 DeepSeek 兼容接口，也可以配置：

```env
DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat
```

### 5. 启动应用

```bash
python app.py
```

打开浏览器访问：

```text
http://127.0.0.1:5000
```

## 测试

项目已包含基础回归测试，可直接运行：

```bash
pytest -q tests/test_app.py
```

## 运行效果

用户上传 Excel 文件后，系统会返回：

- 数据摘要信息
- 分析报告
- ECharts 图表配置
- AI 生成状态标记

## 说明

- 若未配置 AI 接口，系统会自动退化为基础说明版本。
- 目前图表绘制逻辑已经支持根据报告中的关键信息进行更有针对性的展示。
- 上述大模型调用支持 OpenAI 风格接口以及 DeepSeek 兼容接口。

## License

本项目仅用于演示与学习用途，具体开源协议请根据实际部署需求补充。
