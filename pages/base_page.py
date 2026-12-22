from __future__ import annotations

import allure
from playwright.sync_api import Page


class BasePage:
    """Playwright 页面对象基类，封装公共导航、等待与 Allure 截图方法。"""

    def __init__(self, page: Page, base_url: str) -> None:
        self.page = page
        self.base_url = base_url.rstrip("/")

    def open(self, path: str = "/") -> None:
        url = f"{self.base_url}/{path.lstrip('/')}"
        with allure.step(f"打开页面: {url}"):
            self.page.goto(url, wait_until="domcontentloaded")

    def attach_screenshot(self, name: str = "page-screenshot") -> None:
        png = self.page.screenshot(full_page=True)
        allure.attach(png, name=name, attachment_type=allure.attachment_type.PNG)
