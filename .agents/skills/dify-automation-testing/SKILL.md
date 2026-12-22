---
name: dify-automation-testing
description: >-
  Generate and execute Pytest API, SSE streaming, and Playwright Web UI automated
  tests (with Allure reporting) for Dify native Agents (/agents), Workflows,
  Chatflows, and RAG datasets in this project. Activate ONLY when the user
  explicitly asks to perform, generate, or run automated testing (e.g.,
  "进行自动化测试", "生成自动化测试用例", "跑自动化测试"). Never activate during
  ordinary Agent/Workflow creation or configuration requests unless testing is
  explicitly requested.
---

# Dify 自动化测试按需生成与执行技能 (`dify-automation-testing`)

本技能用于在用户**明确要求“进行自动化测试”**时，为目标 Dify 原生 Agent（`/agents`）、Workflow 或知识库生成标准化 API + SSE + Playwright UI 自动化测试代码并执行验证。

## 触发边界（严格遵守）

- **仅按需触发**：只有当用户明确说出“进行自动化测试”、“生成自动化测试”、“写测试并跑一下”等测试指令时才执行本技能。
- **严禁越界预生成**：若用户仅要求“创建一个新的 Agent / Workflow / Skill / 工具”，只交付应用本身，不生成或修改 `tests/`、`pages/` 下的测试代码。

---

## 标准执行步骤

### 第 1 步：识别被测目标类型与采集凭据

1. **严禁混淆原生 Agent 与 Chatflow**：
   - **原生 Agent（`/agents` 模块）**：Console 接口路径为 `/console/api/agent` 与 `/console/api/agent/{agent_id}/composer`，Service API `/v1/info` 返回 `mode == "agent"`，**仅支持 `streaming` 流式响应（`blocking` 必返回 `400`）**。
   - **Workflow / Chatflow（`/apps` 工作室模块）**：Console 接口路径为 `/console/api/apps`，`mode` 为 `workflow` 或 `advanced-chat`。
2. **查询或确认被测应用 ID 与 API Key**：
   - 使用 [dify_console_client.py](../../../core/dify_console_client.py) 登录查询目标 `agent_id` / `app_id`；
   - 若尚未开启后端服务 API 或未创建 API Key，对原生 Agent 调用 `POST /agent/{id}/api-enable` (`{"enable_api": true}`) 与 `POST /agent/{id}/api-keys` 获取密钥；
   - 将新增的 `ID` 与 `API_KEY` 注册到 [.env](../../../.env) 和 [settings.py](../../../config/settings.py) 的 `Settings` 模型中。

### 第 2 步：检查前置依赖服务健康状态

在生成或运行测试前，确认以下两项就绪：
1. **本地工具与 Mock LLM 服务（端口 `18000`）**：检查 `http://127.0.0.1:18000/health` 是否返回 `200`；若未启动，后台拉起 `uvicorn mock_llm.server:app --host 0.0.0.0 --port 18000`。
2. **Dify 原生 Agent 沙盒容器**：若被测对象为 `/agents` 原生 Agent，确保 `docker-agent_backend-1` 与 `docker-local_sandbox-1` 处于 `Up` 状态。

### 第 3 步：生成 API / SSE 流式自动化用例（`tests/api/`）

详细代码模板与断言规范请按需读取 [dify_test_patterns.md](./references/dify_test_patterns.md)。核心覆盖维度：
1. **元数据与类型校验（`@pytest.mark.smoke`）**：调用 `get_app_info()` 断言 `mode == "agent"`（或 `workflow`），并通过 `/composer` 校验工具、Skill、文件、知识库均处于已发布挂载状态。
2. **工具调用链校验（`@pytest.mark.sse`）**：使用 `chat_streaming()`，断言预期工具名出现在 `sse.called_tools` 中，且 `sse.dify_answer_text` 包含工具返回的确定性字段。
3. **RAG 知识检索与沙盒文件读取校验**：断言回答中准确引用知识库规范编号或沙盒挂载文件中的专有字段。
4. **Skill 技能与沙盒脚本校验**：触发挂载的 Skill，断言输出符合 `SKILL.md` 规定的结构化标识头及脚本计算结论。
5. **协议与异常边界校验**：对原生 Agent 校验多轮 `conversation_id` 上下文保持，并断言 `chat_blocking()` 返回 `400`（仅支持流式模式）；对 Workflow 校验必填参数缺失返回 `400`。

### 第 4 步：生成 Playwright UI 自动化用例（`pages/` & `tests/ui/`）

1. 复用或扩展 Page Object：
   - 原生 `/agents` 模块统一使用 [agents_page.py](../../../pages/agents_page.py)（`AgentsPage`）；
   - `/apps` 工作流画布统一使用 [workflow_page.py](../../../pages/workflow_page.py)（`WorkflowPage`）。
2. **双语定位器要求**：Playwright 默认 Chromium 环境可能渲染英文界面（如 `Agents` / `Configure` / `Access` / `Backend Service API`），所有文本/标题定位器必须使用中英双语正则（例如 `re.compile(r"访问入口|Access", re.IGNORECASE)`）。
3. 关键页面节点调用 `attach_screenshot(...)` 将截图挂载至 Allure 报告。

### 第 5 步：执行验证与输出报告指引

1. 仅针对新增或变更的测试文件定向执行验证，避免无关慢速回归：
   ```powershell
   .\.venv\Scripts\pytest.exe tests/api/test_<target>.py tests/ui/test_<target>_ui.py -v
   ```
2. 全部 `PASSED` 后，向用户汇报通过用例清单，并提示可通过 `allure serve reports/allure-results` 查看可视化测试报告与 SSE 追踪附件。
