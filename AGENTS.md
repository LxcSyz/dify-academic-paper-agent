# 项目级工作空间规范 (Workspace Rules)

## 1. 自动化测试“按需生成”硬性规则（最高优先级）

1. **平时不主动生成或运行测试**：
   - 当用户要求**创建、修改、配置或调试 Dify Agent、Workflow、Skill、自定义工具或知识库**时，**只完成 Dify 应用/Agent 本身的创建、配置、发布或问题修复**。
   - 在用户未明确要求测试前，**严禁主动新建或修改 `tests/`、`pages/` 下的自动化测试代码，也不要主动运行 `pytest` 回归套件**。
2. **仅在用户明确发出测试指令时触发 Skill**：
   - 只有当用户明确说出 **“进行自动化测试”**、**“生成自动化测试”**、**“补齐自动化用例”** 或 **“跑一下自动化测试”** 等指令时，才读取并激活项目技能 [`.agents/skills/dify-automation-testing/SKILL.md`](./.agents/skills/dify-automation-testing/SKILL.md)，按该技能流程生成并执行 API / SSE / Playwright UI 测试及 Allure 报告附件。

## 2. Dify 应用形态区分规范

- 当用户提到创建或操作 **Agent** 时，一律指 Dify 左侧菜单 **`Agents`（`/agents` 原生模块，`mode="agent"`，Console API 为 `/console/api/agent`）**，**绝不能**在「工作室（`/apps`）」中创建 `CHATFLOW`（`advanced-chat`）或旧版 `agent-chat` 来冒充原生 Agent。
- 仅当用户明确要求创建 **Chatflow** 或 **Workflow** 时，才使用 `/apps` 工作室模块。
