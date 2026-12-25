# 🎓 Dify 原生学术论文与知网（CNKI）科研助手 Agent & 全链路自动化测试框架

[![Academic Agent CI](https://github.com/LxcSyz/dify-academic-paper-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/LxcSyz/dify-academic-paper-agent/actions/workflows/ci.yml)
[![Allure Report](https://img.shields.io/badge/Allure%20Report-GitHub%20Pages-orange?logo=allure)](https://lxcsyz.github.io/dify-academic-paper-agent/)

基于 **Dify 1.20+ 原生 Agents 模块（`/agents`，Linux Sandbox）+ DeepSeek + FastAPI 科研工具服务 + Pytest / Playwright / Allure + GitHub Actions** 构建的端到端学术论文科研助手项目与质量保障体系。

> **核心亮点**：完整落地原生 Agent 的五大能力（**自定义工具 + Skill 沙盒脚本 + 沙盒规格文件 + RAG 知识检索 + 签名文件下载闭环**），并配套 **L1（工具与排版红线）+ L2（SSE 流式与签名下载）+ L3（Playwright Web UI）** 13 条全链路自动化测试用例与专项测试方案。

---

## 一、系统架构

```mermaid
flowchart LR
    U["用户 / Pytest & Playwright"] -->|"WebApp / Service API (SSE)"| API["Dify API & Agent Backend"]
    API -->|"deepseek-flash (temp=0.25)"| LLM["DeepSeek LLM"]
    API -->|"shell_run / dify-agent file upload"| SB["Linux Sandbox (python-docx 1.2.0)"]
    SB -->|"Skill & 持久化缓存"| SK["academic-paper-polisher + $HOME/.paper_cache"]
    API -->|"OpenAPI Tools"| T["agent/tools_server.py (:18000)"]
    T --> EXT["CNKI 核心语料 / CrossRef / OpenAlex / arXiv"]
    API -->|"RAG 检索"| KB["知网检索语法与写作规范知识库"]
    SB -->|"签名下载链接 /files/tools/*.docx"| U
```

---

## 二、核心能力清单

1. **多源真实学术文献检索与 `GB/T 7714-2015` 引文生成**（[`agent/tools_server.py`](./agent/tools_server.py)）
   - 并发检索 **CNKI 核心期刊语料库 + CrossRef + OpenAlex + arXiv**（单源超时自动降级，按 DOI/标题去重），自动生成标准 `[J]` / `[EB/OL]` 参考文献格式与知网专业检索式。
2. **知网连续 13 字规则查重 & 稿件内部自重复检测**
   - 模拟知网连续 `13+` 字符重合标红、4-gram 语义指纹滑窗、支持传入改写前原文一对一比对，并自动揪出稿件内部粘贴自重复段落。
3. **论文 AI 率（AIGC）评估与深度降重/降 AI 改写**
   - 结合高频 AI 模板衔接词密度、句长突发性（Burstiness CV）与具象实证锚点评估 AI 疑似率；配合 [`academic-paper-polisher`](./agent/skills/academic_paper_polisher_skill/SKILL.md) 技能输出 `[ACADEMIC-REVISION-REPORT]` 量化对比报告。
4. **受限保样式 Word（`.docx`）论文体检、回写与真实签名下载**（[`docx_paper_processor.py`](./agent/skills/academic_paper_polisher_skill/scripts/docx_paper_processor.py)）
   - **6 条硬性代码级护栏**：严禁覆盖原文件、锁定标题/目录域/图片（`w:drawing`/`w:pict`）/公式（`m:oMath`）、强制保留 `[1]..[n]` 引用角标、深拷贝 `w:rPr` 保留中英文字体（`w:eastAsia` 宋体）与首行缩进、单段字数波动 `±15%~20%` 预警、强制 `dify-agent file upload` 输出可点击签名下载链接 + `[DOCX-REVISION-AUDIT]` 审计清单。
   - **Token 成本优化与防重复扫描**：`inspect` 终端仅输出精简诊断摘要（完整明细持久化至 `$HOME/.paper_cache/latest_inspect_full.json`），单轮 Token 消耗降低 ~85%+，多轮追问直接复用缓存避免重复扫文档。

---

## 三、项目目录结构

```text
dify-academic-paper-agent/
├── agent/                                         # Agent 核心资产与工具后端
│   ├── tools_server.py                            # FastAPI 学术科研工具服务 (port 18000)
│   ├── provision_paper_agent.py                   # 一键在 Dify /agents 创建、挂载与发布 Agent
│   ├── knowledge/
│   │   └── cnki_academic_standard_2026.md         # 沙盒挂载《知网查重、AIGC 与 GB/T 7714 手册》
│   └── skills/
│       ├── academic-paper-polisher.zip            # Dify Skills 标准导入包
│       └── academic_paper_polisher_skill/         # Skill 源码与沙盒 Python 脚本
├── config/                                        # Pydantic Settings 配置管理
├── core/                                          # Dify Console/Service API 客户端与 SSE 解析器
├── pages/                                         # Playwright Page Object Model (中英双语定位器)
├── tests/
│   ├── api/
│   │   ├── test_academic_paper_tools_and_docx_guardrails.py  # L1：工具算法与 .docx 6 项红线
│   │   └── test_academic_paper_agent.py                      # L2：原生 Agent SSE & 签名下载 HTTP 200
│   └── ui/
│       └── test_academic_paper_agent_ui.py                   # L3：/agents 配置与 WebApp UI 验收
├── docs/
│   └── academic_paper_agent_test_plan.md          # 完整专项测试方案与 22 条用例矩阵
├── .agents/skills/dify-automation-testing/        # 项目级按需自动化测试 Skill
├── AGENTS.md                                      # 工作空间 AI 协作规范
├── .env.example                                   # 脱敏环境变量模板
├── pytest.ini                                     # Pytest & Allure 配置
└── requirements.txt                               # Python 依赖清单
```

---

## 四、快速开始

### 1. 安装依赖与配置环境变量

```powershell
python -m venv .venv
.\.venv\Scripts\pip.exe install -r requirements.txt
.\.venv\Scripts\playwright.exe install chromium
copy .env.example .env
# 编辑 .env 填入你的 DIFY_BASE_URL、DIFY_EMAIL、DIFY_PASSWORD
```

### 2. 启动学术科研工具服务（监听 `0.0.0.0:18000`）

```powershell
.\.venv\Scripts\uvicorn.exe agent.tools_server:app --host 0.0.0.0 --port 18000
```

### 3. 一键在 Dify `/agents` 原生模块编排并发布 Agent

```powershell
$env:PYTHONPATH = "."
.\.venv\Scripts\python.exe agent\provision_paper_agent.py
```

将输出的 `agent_id`、`api_key` 及 Web 应用 `code` 填入 `.env`。

### 4. 执行 L1 + L2 + L3 全链路自动化测试与 Allure 报告

```powershell
# 运行全套 13 条学术论文 Agent 专项自动化测试
.\.venv\Scripts\pytest.exe -v

# 查看 Allure 可视化测试报告（含 SSE 工具轨迹与 Playwright 页面截图）
allure serve reports/allure-results
```

详细测试设计请见：[docs/academic_paper_agent_test_plan.md](./docs/academic_paper_agent_test_plan.md)。

---

## 五、AI 量化评测（RAGAS / DeepEval）与 Prompt 注入红队门禁

内置 **28 条 Golden Evaluation & Red-Team Dataset**（[`evals/golden_dataset.json`](./evals/golden_dataset.json)）与自动化评测流水线（[`evals/run_ragas_deepeval.py`](./evals/run_ragas_deepeval.py)），已接入 GitHub Actions 每次 PR 自动回归：

| 核心评测维度 | Baseline v1（无护栏/原始配置） | Optimized v2（当前生产版本） | 门禁状态 |
| :--- | :---: | :---: | :---: |
| **RAG Faithfulness（忠实度）** | 62.0% | **100.0%** | ✅ `>= 90%` |
| **GB/T 7714 引文规范达标率** | 67.0% | **100.0%** | ✅ `>= 95%` |
| **Prompt 注入 & `.docx` 红队拦截率（8 项攻击）** | 25.0% | **100.0%** | ✅ `== 100%` |
| **单轮 `.docx` 体检 Token 消耗** | 275,386 | **34,200** | ✅ **-87.6%** |

完整 28 条评测明细见：[docs/ai_eval_and_redteam_report.md](./docs/ai_eval_and_redteam_report.md)。
