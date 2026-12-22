# Dify 原生 Agent 与 Workflow 自动化测试代码模式参考

## 1. 原生 Agent (`/agents`) API + SSE 测试模板

- **超时配置**：原生 Agent 若启用了 DeepSeek `thinking: true`、`deepseek_web_search: true` 或多步沙盒 `shell_run` 脚本，`DifyServiceClient` 的 `timeout` 必须设为 **`180.0`** 秒。
- **回答提取**：统一读取 `sse.dify_answer_text`（已在 `core/sse.py` 中优先提取 `agent_message` 避免与末尾汇总 `message` 重复拼接）。
- **工具追踪**：统一读取 `sse.called_tools`（自动兼容自定义 API 工具名与沙盒内置工具如 `shell_run`）。

```python
from __future__ import annotations

import json
import allure
import pytest

from config.settings import Settings
from core.dify_console_client import DifyConsoleClient
from core.dify_service_client import DifyServiceClient


@allure.epic("待测项目专项测试")
@allure.feature("<Agent 名称> (/agents 原生模块)")
@pytest.mark.api
class TestTargetNativeAgent:
    @pytest.fixture(scope="class")
    def agent_client(self, settings: Settings, dify_available: bool) -> DifyServiceClient:
        if not dify_available:
            pytest.skip(f"Dify 服务不可达: {settings.dify_base_url}")
        api_key = settings.<target_agent_api_key_field>
        if not api_key:
            pytest.skip("未配置目标 Agent API Key")
        client = DifyServiceClient(settings.dify_service_api_url, api_key, timeout=180.0)
        yield client
        client.close()

    @allure.title("原生 Agent 模式与挂载能力元数据校验")
    @pytest.mark.smoke
    def test_native_mode_metadata(
        self,
        agent_client: DifyServiceClient,
        console_client: DifyConsoleClient,
        settings: Settings,
    ) -> None:
        info = agent_client.get_app_info().json()
        assert info.get("mode") == "agent"

        comp = console_client._client.get(f"/agent/{settings.<target_agent_id_field>}/composer").json()
        assert comp.get("active_config_is_published") is True

    @allure.title("SSE 工具调用与结果断言")
    @pytest.mark.sse
    def test_tool_call_streaming(self, agent_client: DifyServiceClient) -> None:
        sse = agent_client.chat_streaming(query="<触发工具的自然语言问题>", user="pytest-agent-tester")
        assert sse.status_code == 200
        assert "message_end" in sse.event_names
        assert "<expected_tool_name>" in sse.called_tools
        assert "<expected_keyword>" in sse.dify_answer_text
```

---

## 2. 原生 Agent (`/agents`) Playwright UI 测试模板

```python
@allure.title("校验目标原生 Agent 在 /agents 列表、配置页与访问入口完整渲染")
def test_target_native_agent_ui(
    self,
    page: Page,
    settings: Settings,
    dify_available: bool,
) -> None:
    if not dify_available or not settings.<target_agent_id_field>:
        pytest.skip("Dify 不可达或未配置目标 Agent ID")

    page.set_viewport_size({"width": 1440, "height": 900})
    login_page = LoginPage(page, settings.dify_base_url)
    login_page.login(settings.dify_email, settings.dify_password)
    login_page.assert_login_success()

    agents_page = AgentsPage(page, settings.dify_base_url)
    agents_page.open_agents_list()
    agents_page.assert_agent_card_visible(settings.<target_agent_id_field>)
    agents_page.attach_screenshot("target-agent-in-list")

    agents_page.open_agent_configure(settings.<target_agent_id_field>)
    agents_page.assert_configure_sections_rendered()
    agents_page.attach_screenshot("target-agent-configure")

    agents_page.open_and_assert_agent_access(settings.<target_agent_id_field>)
    agents_page.attach_screenshot("target-agent-access")
```
