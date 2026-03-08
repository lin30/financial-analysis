# 财务报表分析 Agent (本地模型版)

这是一个基于 Python 和本地大模型 (Ollama) 的智能财务分析工具。它能够自动获取 A 股上市公司的财务报表，并按照张新民教授的“八看”框架进行深度分析。

## 特点

*   🔒 **隐私安全**: 数据完全在本地运行，不上传云端。
*   💰 **完全免费**: 使用开源模型 (如 Qwen2.5, Llama3)，无需支付 API 费用。
*   📊 **专业分析**: 自动抓取数据并生成基于“八看”框架的专业报告。

## 快速开始

### 1. 准备环境

首先，确保你安装了 [Ollama](https://ollama.com/)。

然后，拉取一个强大的中文分析模型（推荐 `qwen2.5` 或 `deepseek-r1`）：

```bash
ollama pull qwen2.5
```

### 2. 安装项目依赖

```bash
pip install -r requirements.txt
```

### 3. 配置 (可选)

项目默认配置为连接本地 Ollama 的 `qwen2.5` 模型。如果你想换其他模型（例如 `llama3`），请编辑 `.env` 文件：

```bash
LLM_MODEL=llama3
```

### 4. 运行分析

```bash
python3 main.py 贵州茅台
```

## 常见问题

*   **报错 `model not found`**: 请确保你运行了 `ollama pull <模型名>`。
*   **报错 `Connection refused`**: 请确保 Ollama 应用程序已启动。
