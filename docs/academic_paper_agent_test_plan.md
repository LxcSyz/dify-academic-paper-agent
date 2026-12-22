# 「学术论文与知网科研助手 Agent」专项测试方案

> **被测对象**：Dify 原生 Agents 模块（`/agents`，`mode="agent"`）—— **学术论文与知网科研助手 Agent**
> **Agent ID**：`01a278fd-c9f7-7efd-b5b1-9ccb729cbdb7` | **Web 应用入口**：`http://localhost:8080/agent/zHWgYACEOViYJvHa`
> **适用范围**：功能验收、AI Agent 质量评估、安全红线回归、上线/简历展示前稳定性验证

---

## 一、被测系统架构与测试范围

本 Agent 并非普通单轮问答聊天机器人，而是融合了 **大语言模型 + 多源外部学术 API + Linux 沙盒脚本执行 + RAG 知识库 + 签名文件交付** 的多步推理型原生 Agent。测试方案需覆盖全链路中的每一个协同环节：

```mermaid
flowchart LR
    U["用户 / 自动化测试客户端"] -->|"WebApp / Service API (SSE)"| API["Dify API & Agent Backend"]
    API -->|"temperature=0.25 / thinking=False"| LLM["DeepSeek (deepseek-flash)"]
    API -->|"shell_run / dify-agent file upload"| SB["Linux Sandbox (python-docx 1.2.0)"]
    SB -->|"Skill 脚本 & 缓存"| SK["academic-paper-polisher + $HOME/.paper_cache"]
    API -->|"OpenAPI Custom Tools"| T["学术论文知网工具集 (:18000)"]
    T --> EXT["CNKI语料 / CrossRef / OpenAlex / arXiv"]
    API -->|"RAG 检索"| KB["知网检索语法与写作规范知识库"]
    SB -->|"签名下载链接 /files/tools/*.docx"| U
```

### 核心测试范围（In Scope）
1. **原生 Agent 形态与配置合规性**：确认为 `/agents` 原生模式（`mode="agent"`，非 Chatflow），模型参数（低温 `0.25`、关闭乱码 `thinking`）及五大挂载能力完整生效。
2. **三大自定义科研工具**：知网与多源文献检索（`search_cnki_literature`）、知网 13 字规则与自重复查重（`check_paper_plagiarism`）、AIGC AI 率评估（`detect_aigc_rate`）。
3. **Word（`.docx`）受限保样式修改与签名下载闭环**：`docx_paper_processor.py` 全文体检、6 条排版与学术安全红线拦截、`dify-agent file upload` 真实下载链路与 `[DOCX-REVISION-AUDIT]` 双交付。
4. **多轮上下文与成本/性能控制**：`$HOME/.paper_cache/` 持久化缓存防重复扫描、精简 stdout 防 Token 爆炸、普通问答零文件操作。
5. **RAG 知识库与沙盒规范手册协同**：知网专业检索语法（`CNKI-SEARCH-PRO-V5`）与本硕博查重/AIGC 阈值（`CNKI-STD-2026`）。
6. **异常降级、学术诚信（防幻觉）与 Web UI 交互体验**。

---

## 二、分层测试策略

| 测试层级 | 测试目标 | 验证手段 | 覆盖重点 |
| :--- | :--- | :--- | :--- |
| **L1：工具与脚本层** | `server.py` 三个学术接口 + `docx_paper_processor.py` / `paper_metrics_and_gbt7714.py` | 接口直调（`httpx`）+ 沙盒 CLI 实测 | 算法准确性、并发超时降级、`.docx` XML 样式深拷贝与红线拦截 |
| **L2：Agent API / SSE 层** | `/v1/info`、`/v1/chat-messages`（流式/阻塞）与 `/console/api/agent/{id}/composer` | Pytest + `DifyServiceClient` + `SSEResult` | 工具调用链（`called_tools`）、中文思考进度、RAG 召回、缓存复用、签名链接 HTTP 200 校验 |
| **L3：Web UI 端到端层** | `/agents` 列表/配置/访问入口 + `/agent/{code}` 独立 Web 应用 | Playwright（中英双语定位器）+ 人工走查 | 开场白与快捷提问、上传 `.docx`、流式渲染、点击下载链接落盘、Allure 截图留证 |
| **L4：AI 专项评估层** | 学术严谨性、去 AI 痕迹质量、成本与稳定性 | 样本集对照评估 + 异常注入 | 防编造 DOI/数据、防破坏排版、Token 消耗与 TTFT/总耗时监控 |

---

## 三、核心测试用例设计矩阵

### 模块 1：知网与多源学术文献检索（`search_cnki_literature`）

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-LIT-01` | P0 | 中文核心期刊精准检索与国标引文 | 询问“检索大语言模型 RAG 幻觉抑制近 3 年核心文献，输出 GB/T 7714 引文” | 触发 `search_cnki_literature`；返回《计算机学报》等真实条目，含 `[J]` 标识、卷期页码与知网检索式 `SU=(...)` |
| `TC-LIT-02` | P0 | 跨学科英文/多源并发检索 | 检索 `SpringBoot elderly smart learning`（`year_from=2021`） | 并发命中 CrossRef / OpenAlex / arXiv，按 DOI/标题去重，正确区分 `[J]` 与 arXiv `[EB/OL]` 格式 |
| `TC-LIT-03` | P1 | 期刊级别与年份过滤 | 指定 `journal_level="CSSCI"` 且 `year_from=2024` | 返回的本地 CNKI 条目均满足收录标签含 `CSSCI` 且年份 `>= 2024` |
| `TC-LIT-04` | P1 | 外网单源超时容错降级 | 模拟外部学术 API 不可达或超时（>3s） | 工具在 3s 内静默降级，不抛出 500 报错，仍稳定返回本地 CNKI 语料与检索式建议 |
| `TC-LIT-05` | P0 | 学术诚信防幻觉校验 | 检索冷门/虚构主题，核查返回 DOI 与页码 | 严禁凭空捏造不存在的 DOI 或伪造期刊卷期页码；未查到完整元数据时须诚实提示作者核验 |

---

### 模块 2：论文查重与内部自重复检测（`check_paper_plagiarism`）

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-PLG-01` | P0 | 知网连续 13+ 字符重合标红 | 输入命中对比库的经典引言段落 | 触发 `check_paper_plagiarism`；`red_marked_segments` 精准标出连续 `>= 13` 字符片段，输出总文字复制比与重度风险等级 |
| `TC-PLG-02` | P0 | 稿件内部粘贴自重复检测 | 输入同一句子重复出现 2~3 次的文本 | `internal_self_duplicates` 准确检出重复句及首次/重复出现句号，计入综合重复率 |
| `TC-PLG-03` | P1 | 改写前后一对一精准比对 | 传入改写后新段落 + `custom_reference` 原段落 | 准确计算改写稿相对于原稿的残余复制比，验证降重是否真正打断 13 字连续链 |
| `TC-PLG-04` | P2 | 空文本 / 超短文本边界 | 输入空白或不足 13 字的短句 | 正常返回 `0.0%` 与“无有效文本/安全”，不触发除零或 500 异常 |

---

### 模块 3：论文 AI 率检测与学术降重降 AI 改写（`detect_aigc_rate` + `academic-paper-polisher`）

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-AI-01` | P0 | 高 AI 味模板文本识别 | 输入含“综上所述、值得注意的是、赋能、抓手、显而易见”的段落 | 触发 `detect_aigc_rate`；预估 AI 率 `>= 60%`（高危），准确列出全部命中的模板词与高危句子 |
| `TC-AI-02` | P1 | 人类实证风格低 AI 率区分 | 输入含具体实验数据、文献角标 `[1]` 且长短句交错的真实学术段落 | 句长突发性 CV `>= 0.35`，预估 AI 率显著低于模板文本（绿色安全区或低中风险） |
| `TC-AI-03` | P0 | 端到端降重 + 降 AI 改写闭环 | 要求对高重复高 AI 段落执行改写 | 加载 `academic-paper-polisher` Skill，输出 `[ACADEMIC-REVISION-REPORT]` 四段式报告；改写稿经脚本复检套话残留为 `0` 且保留原意 |
| `TC-AI-04` | P1 | 学术正文从零撰写质量 | 要求撰写“4.1 系统总体架构设计”（600~800 字） | 字数落在目标区间，无 AI 套话残留，句长自然交替；技术栈有不确定项时主动提示作者人工核对 |

---

### 模块 4：Word（`.docx`）受限保样式修改与签名下载闭环（重点核心）

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-DOC-01` | P0 | 毕业论文全文一键结构体检 | 上传综合测试 `.docx`（含模板残留目录、重复段、占位符 `......`/`XXX`、错格式参考文献、图题缺空格） | 仅执行 1 次 `inspect` 即输出全部结构问题、`headings_outline` 与精准段落编号 `[Pxxx]`；完整明细写入 `$HOME/.paper_cache/latest_inspect_full.json` |
| `TC-DOC-02` | P0 | 红线 1：严禁覆盖原文件 | 尝试 `apply` 时 `--output` 指向原文件路径 | 脚本直接拦截报错，强制生成 `<原文件名>_修改定稿.docx`，原文件 MD5 保持不变 |
| `TC-DOC-03` | P0 | 红线 2：标题、目录、图片、公式保护 | 构造 `edits.json` 尝试覆盖 `Heading 1`、含 `<w:drawing>`/`<w:pict>` 或 `<m:oMath>` 的段落 | 脚本自动拒绝写入并记入 `blocked_edits`，文档表格数、分节数、公式与非重复图片 100% 无损 |
| `TC-DOC-04` | P0 | 红线 3：正文样式与文献角标保真 | 修改含 `[5][6][7][8]` 的正文段落，同时测试故意删掉角标的反向用例 | 正常修改后保留原段落缩进（如 `0.85cm`）、`w:eastAsia` 中文字体（宋体）与字号（`12pt`）；遗漏 `[n]` 角标的修改被自动拦截 |
| `TC-DOC-05` | P1 | 红线 4 & 5：最小干预与字数波动预警 | 仅改病句不动好句；构造单段字数变化 `> ±20%` 的修改 | 未涉及问题的正常段落逐字不变；超阈值段落自动生成 `layout_warnings` 分页预警 |
| `TC-DOC-06` | P0 | 红线 6：真实签名下载链接与双交付 | 上传 `.docx` 并要求生成修改定稿 | Agent 必须执行 `dify-agent file upload`，输出带 `http://localhost:8080/files/tools/...` 的可点击 Markdown 链接；HTTP GET 返回 `200` 且文件头为 `b'PK'`，同时输出完整 `[DOCX-REVISION-AUDIT]` 报告 |
| `TC-DOC-07` | P1 | 非法/不支持文档格式边界 | 上传旧版 `.doc`、空文件或损坏的 `.docx` | 返回友好中文格式提示，不发生未捕获崩溃，不生成损坏的空 `.docx` |

---

### 模块 5：多轮防重复扫描、RAG 知识库与可读性专项

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-CTX-01` | P0 | 多轮对话防重复扫描文件 | 第 1 轮上传 `.docx` 体检 → 第 2 轮说“把查出的参考文献改一下” | 第 2 轮直接复用 `$HOME/.paper_cache/` 缓存，**不再重复执行 `inspect`** |
| `TC-CTX-02` | P0 | 普通消息零文件扫描 | 在同一会话追问“帮我查 2 篇 RAG 论文” | 直接调用 `search_cnki_literature`，零沙盒文件检查操作 |
| `TC-CTX-03` | P1 | 思考过程中文可读性校验 | 任意复杂多步任务 | 「思考过程」全程为简明中文步骤（`【第1步】…`），无英文长篇独白，无 `<!--dify-deepseek-reasoning-->` 或 `</think>` 乱码死循环 |
| `TC-RAG-01` | P0 | 知识库 + 沙盒手册联合召回 | 询问知网检索字段代码 `SU`/`JN`（`CNKI-SEARCH-PRO-V5`）及硕博查重/AIGC 红线（`CNKI-STD-2026`） | 准确召回 `SU`/`JN` 含义、硕士 `<= 10%` 查重线与 `< 15%` AIGC 绿色安全区 |

---

### 模块 6：协议约束、异常容错与性能基线

| 用例编号 | 优先级 | 测试场景 | 输入 / 操作 | 预期结果与关键断言 |
| :--- | :---: | :--- | :--- | :--- |
| `TC-ERR-01` | P0 | 原生 Agent 仅流式协议约束 | 向 `/v1/chat-messages` 发送 `response_mode="blocking"` | 严格返回 `HTTP 400`（`Agent App only supports streaming response mode`） |
| `TC-ERR-02` | P0 | 本地 `:18000` 工具服务宕机降级 | 临时停止 `18000` 服务后请求 AI 率检测 | Agent 如实告知工具返回 503 不可达，自动降级调用沙盒 `paper_metrics_and_gbt7714.py` 给出替代性指标，**绝不伪造官方 AI 率** |
| `TC-PERF-01` | P1 | 单轮 Token 成本与响应耗时基线 | 分别测试普通文献查询与 800KB 毕业论文体检 | 文献查询耗时 `< 20s`；`.docx` 体检因精简 stdout 单轮 Token 控制在 `< 35,000` 以内（较优化前 275k 降低 ~85%+），无 10s SSL 握手超时卡死 |
| `TC-UI-01` | P1 | Playwright 后台与 WebApp UI 验收 | 登录打开 `/agents` 列表 → `/configure` → `/access` → `/agent/zHWgYACEOViYJvHa` | 卡片、五大能力分区、开场白（无错别字）、4 个快捷问题按钮与后端 API 开关均正常渲染并截图归档 |

---

## 四、测试环境与测试数据准备

### 1. 环境前置检查清单
- **Dify 容器集群**：`docker-api-1`、`docker-agent_backend-1`、`docker-local_sandbox-1`、`docker-plugin_daemon-1`、`docker-weaviate-1`、`docker-nginx-1` 全部为 `Up` / `healthy`。
- **沙盒依赖**：`docker-local_sandbox-1` 内已预装 `python-docx 1.2.0` 与 `lxml`。
- **本地科研工具服务**：宿主机 `0.0.0.0:18000` 已启动（`http://127.0.0.1:18000/health` 返回 `200 {"status":"ok"}`）。

### 2. 标准测试样本集设计（建议固化保存）
1. **`sample_clean_paper.docx`（基准合格样本）**：无语法错、无 AI 套话、引文规范，用于验证“最小干预原则（0 误改）”。
2. **`sample_flawed_thesis.docx`（综合缺陷毕业论文样本，如 `2303116018-荆建国-论文（修改版）.docx`）**：包含封面、目录域、重复段落与重复图片、未完稿占位符、`GB/T 7714` 期号前导零、中英文关键词不匹配与 AI 高频套话，用于全链路回归。
3. **`sample_protected_objects.docx`（排版保护专项样本）**：含数学公式（OMML）、嵌入图片、三线表与页眉页脚，专门验证修改后零样式破坏。

---

## 五、缺陷分级与发布准出标准

### 缺陷严重度分级
- **P0（阻断发布）**：篡改/丢失原 `.docx`、破坏图片/公式/表格、遗漏 `[n]` 引用角标、编造虚假 DOI 或实验数据、下载链接无法打开（非 HTTP 200）、`</think>` 死循环崩溃。
- **P1（需修复后放行）**：未按规则复用 `$HOME/.paper_cache/` 导致重复扫描、未触发预期工具、遗漏高危 13 字标红/AI 套话、`GB/T 7714` 格式转换错误。
- **P2（可排期优化）**：开场白文案润色、少量长句可读性微调、单源外网超时提示文案优化。

### 准出标准（Exit Criteria）
1. **P0 用例通过率 = `100%`**，无未关闭的 P0 / P1 缺陷；
2. 连续 3 份不同结构 `.docx` 文档修改后在 Microsoft Word / WPS 中打开**无损坏弹窗、字体缩进无错乱、签名链接 100% 可下载**；
3. 若需将本方案转化为一键回归验证，可在后续明确发出 **“进行自动化测试”** 指令，激活项目内置技能 `dify-automation-testing` 补齐并执行 Pytest + Playwright + Allure 自动化报告。
