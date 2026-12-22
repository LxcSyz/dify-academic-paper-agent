from __future__ import annotations

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """学术论文与知网科研助手 Agent 项目配置（优先读取 .env 与系统环境变量）。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Dify 服务地址与管理员 Console 登录凭据
    dify_base_url: str = "http://localhost:8080"
    dify_email: str = "admin@example.com"
    dify_password: str = ""

    # 学术论文与知网科研助手原生 Agent (/agents) 凭据
    dify_paper_agent_id: str = ""
    dify_paper_agent_api_key: str = ""
    dify_paper_webapp_code: str = ""

    # 本地学术科研工具服务配置（监听 0.0.0.0 供 Dify Docker 容器通过 host.docker.internal 访问）
    tools_host: str = "0.0.0.0"
    tools_port: int = 18000

    # Playwright 浏览器配置
    headless: bool = True
    slow_mo: int = 0
    default_timeout: int = 15000

    @property
    def dify_console_api_url(self) -> str:
        return f"{self.dify_base_url.rstrip('/')}/console/api"

    @property
    def dify_service_api_url(self) -> str:
        return f"{self.dify_base_url.rstrip('/')}/v1"

    @property
    def tools_local_url(self) -> str:
        return f"http://127.0.0.1:{self.tools_port}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
