from __future__ import annotations

import re

import allure
from playwright.sync_api import Page, expect

from pages.base_page import BasePage


class LoginPage(BasePage):
    """Dify 登录页 Page Object。"""

    def __init__(self, page: Page, base_url: str) -> None:
        super().__init__(page, base_url)
        self.email_input = page.locator('input[type="email"], input#email').first
        self.password_input = page.locator('input[type="password"], input#password').first
        self.submit_button = page.locator('button[type="submit"]').first

    @allure.step("打开登录页并登录: {email}")
    def login(self, email: str, password: str) -> None:
        self.open("/signin")
        expect(self.email_input).to_be_visible()
        self.email_input.fill(email)
        self.password_input.fill(password)
        self.submit_button.click()

    @allure.step("校验登录成功离开登录页")
    def assert_login_success(self) -> None:
        expect(self.page).not_to_have_url(re.compile(r"/signin"), timeout=15000)
