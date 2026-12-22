from __future__ import annotations

import allure
import pytest
from playwright.sync_api import Page

from config.settings import Settings
from pages.agents_page import AgentsPage
from pages.login_page import LoginPage


@allure.epic("学术论文与知网科研助手 Agent 专项测试")
@allure.feature("L3：原生 Agents 模块 (/agents) 与 WebApp 端到端 UI 验收")
@pytest.mark.ui
class TestAcademicPaperAgentUI:
    @allure.title("TC-UI-01：校验 /agents 列表卡片、五大能力配置区、后端 API 访问入口及 WebApp 对话页")
    def test_academic_paper_agent_ui_configure_and_webapp(
        self,
        page: Page,
        settings: Settings,
        dify_available: bool,
    ) -> None:
        if not dify_available:
            pytest.skip(f"Dify 服务不可达: {settings.dify_base_url}")
        if not settings.dify_paper_agent_id:
            pytest.skip("未配置 DIFY_PAPER_AGENT_ID")

        page.set_viewport_size({"width": 1440, "height": 900})
        login_page = LoginPage(page, settings.dify_base_url)
        login_page.login(settings.dify_email, settings.dify_password)
        login_page.assert_login_success()

        agents_page = AgentsPage(page, settings.dify_base_url)
        agents_page.open_agents_list()
        agents_page.assert_agent_card_visible(settings.dify_paper_agent_id)
        agents_page.attach_screenshot("academic-paper-agent-in-list")

        agents_page.open_agent_configure(settings.dify_paper_agent_id)
        agents_page.assert_configure_sections_rendered()
        agents_page.attach_screenshot("academic-paper-agent-configure")

        agents_page.open_and_assert_agent_access(settings.dify_paper_agent_id)
        agents_page.attach_screenshot("academic-paper-agent-access")

        if settings.dify_paper_webapp_code:
            webapp_url = f"{settings.dify_base_url.rstrip('/')}/agent/{settings.dify_paper_webapp_code}"
            page.goto(webapp_url, wait_until="domcontentloaded")
            page.get_by_text("学术论文与知网科研助手", exact=False).first.wait_for(state="visible", timeout=20000)
            page.get_by_text("GB/T 7714", exact=False).first.wait_for(state="visible", timeout=15000)
            agents_page.attach_screenshot("academic-paper-webapp-home")
