from __future__ import annotations

import base64
import time
from typing import Any, Dict, List, Optional

import allure
import httpx


class DifyConsoleClient:
    """Dify Console API 客户端（用于后台管理接口测试与测试数据前置/清理）。"""

    def __init__(self, base_url: str, timeout: float = 20.0) -> None:
        self.base_url = base_url.rstrip("/")
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout)
        self.access_token: Optional[str] = None

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "DifyConsoleClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    @allure.step("Console API 登录")
    def login(self, email: str, password: str) -> httpx.Response:
        # 新版 Dify (1.x+) 要求密码做 Base64 编码，并在 Cookie 中下发 access_token 与 csrf_token
        encoded_password = base64.b64encode(password.encode("utf-8")).decode("ascii")
        resp = self._client.post(
            "/login",
            json={"email": email, "password": encoded_password, "remember_me": True},
        )
        if resp.status_code != 200:
            # 兼容旧版明文密码
            resp = self._client.post(
                "/login",
                json={"email": email, "password": password, "remember_me": True},
            )

        if resp.status_code == 200:
            body = resp.json()
            data = body.get("data") if isinstance(body, dict) else None
            token = (data or {}).get("access_token") if isinstance(data, dict) else None
            if not token:
                token = resp.cookies.get("access_token")
            if token:
                self.access_token = token
                self._client.headers["Authorization"] = f"Bearer {token}"
            csrf_token = resp.cookies.get("csrf_token")
            if csrf_token:
                self._client.headers["X-CSRF-Token"] = csrf_token
        return resp

    @allure.step("获取应用列表")
    def list_apps(self, page: int = 1, limit: int = 20, name: str = "") -> httpx.Response:
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if name:
            params["name"] = name
        return self._client.get("/apps", params=params)

    @allure.step("创建应用: {name} ({mode})")
    def create_app(
        self,
        name: str,
        mode: str = "chat",
        description: str = "Created by pytest automation",
    ) -> httpx.Response:
        payload = {
            "name": name,
            "mode": mode,
            "description": description,
            "icon_type": "emoji",
            "icon": "🤖",
            "icon_background": "#FFEAD5",
        }
        return self._client.post("/apps", json=payload)

    @allure.step("删除应用: {app_id}")
    def delete_app(self, app_id: str) -> httpx.Response:
        return self._client.delete(f"/apps/{app_id}")

    @allure.step("导出应用 DSL: {app_id}")
    def export_app_dsl(self, app_id: str, include_secret: bool = False) -> httpx.Response:
        return self._client.get(
            f"/apps/{app_id}/export",
            params={"include_secret": str(include_secret).lower()},
        )

    @allure.step("导入应用 DSL")
    def import_app_dsl(self, yaml_content: str, name: Optional[str] = None) -> httpx.Response:
        payload: Dict[str, Any] = {
            "mode": "yaml-content",
            "yaml_content": yaml_content,
        }
        if name:
            payload["name"] = name
        return self._client.post("/apps/imports", json=payload)

    @allure.step("为应用创建 Service API Key: {app_id}")
    def create_app_api_key(self, app_id: str) -> httpx.Response:
        return self._client.post(f"/apps/{app_id}/api-keys")

    # ---------- 原生 Agents (/agents 模块) 管理 ----------

    @allure.step("获取原生 Agents 列表")
    def list_agents(self, page: int = 1, limit: int = 20, name: str = "") -> httpx.Response:
        params: Dict[str, Any] = {"page": page, "limit": limit}
        if name:
            params["name"] = name
        return self._client.get("/agent", params=params)

    @allure.step("获取原生 Agent 详情: {agent_id}")
    def get_agent(self, agent_id: str) -> httpx.Response:
        return self._client.get(f"/agent/{agent_id}")

    # ---------- Workflow 编排与发布 ----------

    @allure.step("保存 Workflow 草稿画布: {app_id}")
    def save_workflow_draft(
        self,
        app_id: str,
        graph: Dict[str, Any],
        features: Optional[Dict[str, Any]] = None,
    ) -> httpx.Response:
        return self._client.post(
            f"/apps/{app_id}/workflows/draft",
            json={"graph": graph, "features": features or {}},
        )

    @allure.step("发布 Workflow 应用: {app_id}")
    def publish_workflow(
        self,
        app_id: str,
        marked_name: str = "v1",
        marked_comment: str = "Published by pytest automation",
    ) -> httpx.Response:
        return self._client.post(
            f"/apps/{app_id}/workflows/publish",
            json={"marked_name": marked_name, "marked_comment": marked_comment},
        )

    # ---------- 知识库（RAG）管理与召回测试 ----------

    @allure.step("上传知识库文档文件: {filename}")
    def upload_file(
        self,
        filename: str,
        content: bytes,
        mime_type: str = "text/markdown",
    ) -> httpx.Response:
        return self._client.post(
            "/files/upload",
            files={"file": (filename, content, mime_type)},
        )

    @allure.step("创建知识库: {name}")
    def create_dataset(self, name: str, description: str = "Created by pytest RAG automation") -> httpx.Response:
        return self._client.post("/datasets", json={"name": name, "description": description})

    @allure.step("删除知识库: {dataset_id}")
    def delete_dataset(self, dataset_id: str) -> httpx.Response:
        return self._client.delete(f"/datasets/{dataset_id}")

    @allure.step("将已上传文件加入知识库并触发异步索引")
    def create_document_from_file(
        self,
        dataset_id: str,
        file_ids: List[str],
        indexing_technique: str = "economy",
        doc_language: str = "Chinese",
    ) -> httpx.Response:
        payload = {
            "indexing_technique": indexing_technique,
            "doc_form": "text_model",
            "doc_language": doc_language,
            "data_source": {
                "type": "upload_file",
                "info_list": {
                    "data_source_type": "upload_file",
                    "file_info_list": {"file_ids": file_ids},
                },
            },
            "process_rule": {"mode": "automatic"},
        }
        return self._client.post(f"/datasets/{dataset_id}/documents", json=payload)

    @allure.step("查询文档异步索引状态: batch={batch}")
    def get_indexing_status(self, dataset_id: str, batch: str) -> httpx.Response:
        return self._client.get(f"/datasets/{dataset_id}/batch/{batch}/indexing-status")

    @allure.step("轮询等待文档索引完成（超时 {timeout}s）")
    def wait_for_indexing_completed(
        self,
        dataset_id: str,
        batch: str,
        timeout: float = 30.0,
        poll_interval: float = 1.0,
    ) -> List[str]:
        """持续轮询异步索引状态，返回经历的状态序列（如 ['waiting', 'indexing', 'completed']）。"""
        seen_statuses: List[str] = []
        deadline = time.time() + timeout
        while time.time() < deadline:
            resp = self.get_indexing_status(dataset_id, batch)
            assert resp.status_code == 200, f"查询索引状态失败: {resp.text}"
            items = resp.json().get("data") or []
            assert items, f"索引状态列表为空: {resp.text}"
            status = items[0].get("indexing_status", "")
            if not seen_statuses or seen_statuses[-1] != status:
                seen_statuses.append(status)
            if status == "completed":
                return seen_statuses
            if status == "error":
                raise AssertionError(f"文档索引失败: {items[0]}")
            time.sleep(poll_interval)
        raise TimeoutError(f"文档在 {timeout}s 内未完成索引，历史状态: {seen_statuses}")

    @allure.step("执行知识库召回测试 (Hit Testing): {query}")
    def hit_testing(
        self,
        dataset_id: str,
        query: str,
        top_k: int = 3,
        search_method: str = "keyword_search",
    ) -> httpx.Response:
        payload = {
            "query": query,
            "retrieval_model": {
                "search_method": search_method,
                "reranking_enable": False,
                "top_k": top_k,
                "score_threshold_enabled": False,
            },
        }
        return self._client.post(f"/datasets/{dataset_id}/hit-testing", json=payload)
