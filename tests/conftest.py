from __future__ import annotations

from typing import Any, Generator

import allure
import httpx
import pytest

from config.settings import Settings, get_settings
from core.dify_console_client import DifyConsoleClient


@pytest.fixture(scope="session")
def settings() -> Settings:
    return get_settings()


@pytest.fixture(scope="session")
def dify_available(settings: Settings) -> bool:
    """探测本地/远程 Dify 服务是否可达。"""
    try:
        resp = httpx.get(settings.dify_base_url, timeout=3.0, follow_redirects=True)
        return resp.status_code < 500
    except httpx.HTTPError:
        return False


@pytest.fixture(scope="session")
def console_client(settings: Settings, dify_available: bool) -> Generator[DifyConsoleClient, None, None]:
    if not dify_available:
        pytest.skip(f"Dify 服务不可达: {settings.dify_base_url}，请先启动 Dify 并配置 .env")
    if not settings.dify_password:
        pytest.skip("未配置 DIFY_PASSWORD，跳过需要 Console 登录的用例")

    with DifyConsoleClient(settings.dify_console_api_url) as client:
        resp = client.login(settings.dify_email, settings.dify_password)
        if resp.status_code != 200:
            pytest.skip(f"Dify Console 登录失败 ({resp.status_code}): {resp.text}")
        yield client


@pytest.hookimpl(tryfirst=True, hookwrapper=True)
def pytest_runtest_makereport(item: Any, call: Any) -> Generator[None, Any, None]:
    """UI 用例失败时，自动将 Playwright 页面截图附加到 Allure 报告中。"""
    outcome = yield
    rep = outcome.get_result()
    if rep.when == "call" and rep.failed:
        page = item.funcargs.get("page")
        if page is not None:
            try:
                png = page.screenshot(full_page=True)
                allure.attach(
                    png,
                    name=f"failure-{item.name}",
                    attachment_type=allure.attachment_type.PNG,
                )
            except Exception:
                pass
