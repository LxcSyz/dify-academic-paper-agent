from __future__ import annotations

import re

import allure
from playwright.sync_api import Page, expect

from pages.base_page import BasePage


class AgentsPage(BasePage):
    """Dify 原生 Agents (/agents) 模块列表、配置与访问入口 Page Object。"""

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.page_heading = page.get_by_role("heading", name=re.compile(r"^Agents?$", re.IGNORECASE)).first
        self.search_input = page.locator(
            'input[placeholder*="搜索 Agent"], input[placeholder*="Search agent" i]'
        ).first
        self.create_button = page.get_by_role("button", name=re.compile(r"创建|Create", re.IGNORECASE)).first

    @allure.step("打开原生 Agents 列表页 (/agents)")
    def open_agents_list(self) -> None:
        self.open("/agents")
        expect(self.page_heading).to_be_visible(timeout=20000)

    @allure.step("校验原生 Agent 卡片在 /agents 列表可见: {agent_id}")
    def assert_agent_card_visible(self, agent_id: str) -> None:
        card_link = self.page.locator(f'a[href*="/agents/{agent_id}/configure"]').first
        expect(card_link).to_be_visible(timeout=15000)

    @allure.step("打开原生 Agent 配置页: {agent_id}")
    def open_agent_configure(self, agent_id: str) -> None:
        self.open(f"/agents/{agent_id}/configure")
        expect(
            self.page.get_by_role("heading", name=re.compile(r"配置|Configure", re.IGNORECASE)).first
        ).to_be_visible(timeout=20000)

    @allure.step("校验原生 Agent 核心能力分区（提示词 / Skill / 文件 / 工具 / 知识检索）完整渲染")
    def assert_configure_sections_rendered(self) -> None:
        section_patterns = [
            re.compile(r"提示词|Prompt|Instructions", re.IGNORECASE),
            re.compile(r"Skills?", re.IGNORECASE),
            re.compile(r"文件|Files?", re.IGNORECASE),
            re.compile(r"工具|Tools?", re.IGNORECASE),
            re.compile(r"知识检索|Knowledge", re.IGNORECASE),
        ]
        for pattern in section_patterns:
            expect(self.page.get_by_text(pattern).first).to_be_visible(timeout=10000)

    @allure.step("打开原生 Agent 访问入口页并校验后端服务 API 已启用: {agent_id}")
    def open_and_assert_agent_access(self, agent_id: str) -> None:
        self.open(f"/agents/{agent_id}/access")
        expect(
            self.page.get_by_role("heading", name=re.compile(r"访问入口|Access", re.IGNORECASE)).first
        ).to_be_visible(timeout=20000)
        expect(
            self.page.get_by_role("heading", name=re.compile(r"后端服务 API|Backend [Ss]ervice API", re.IGNORECASE)).first
        ).to_be_visible(timeout=10000)
        expect(self.page.get_by_text("/v1", exact=False).first).to_be_visible(timeout=10000)
