from __future__ import annotations

import json
import time
from typing import Any, Dict, Optional

import allure
import httpx

from core.sse import SSEResult, parse_sse_lines


class DifyServiceClient:
    """Dify Service API 客户端（基于 App API Key 鉴权，支持阻塞与 SSE 流式调用）。"""

    def __init__(self, base_url: str, api_key: str, timeout: float = 30.0) -> None:
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self._client = httpx.Client(
            base_url=self.base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=timeout,
        )

    def close(self) -> None:
        self._client.close()

    def __enter__(self) -> "DifyServiceClient":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    @allure.step("发送 Chat 消息（阻塞模式）")
    def chat_blocking(
        self,
        query: str,
        user: str = "pytest-user",
        inputs: Optional[Dict[str, Any]] = None,
        conversation_id: str = "",
    ) -> httpx.Response:
        payload = {
            "inputs": inputs or {},
            "query": query,
            "response_mode": "blocking",
            "conversation_id": conversation_id,
            "user": user,
        }
        resp = self._client.post("/chat-messages", json=payload)
        allure.attach(
            json.dumps(payload, ensure_ascii=False, indent=2),
            name="Request Payload",
            attachment_type=allure.attachment_type.JSON,
        )
        allure.attach(
            resp.text,
            name=f"Response ({resp.status_code})",
            attachment_type=allure.attachment_type.JSON,
        )
        return resp

    @allure.step("发送 Chat 消息（SSE 流式模式）")
    def chat_streaming(
        self,
        query: str,
        user: str = "pytest-user",
        inputs: Optional[Dict[str, Any]] = None,
        conversation_id: str = "",
    ) -> SSEResult:
        payload = {
            "inputs": inputs or {},
            "query": query,
            "response_mode": "streaming",
            "conversation_id": conversation_id,
            "user": user,
        }
        t0 = time.perf_counter()
        with self._client.stream("POST", "/chat-messages", json=payload) as resp:
            sse_result = parse_sse_lines(resp.status_code, resp.iter_lines(), start_time=t0)

        allure.attach(
            json.dumps(
                {
                    "status_code": sse_result.status_code,
                    "ttft_ms": sse_result.ttft_ms,
                    "total_ms": sse_result.total_ms,
                    "event_names": sse_result.event_names,
                    "answer": sse_result.dify_answer_text,
                },
                ensure_ascii=False,
                indent=2,
            ),
            name="SSE Stream Summary",
            attachment_type=allure.attachment_type.JSON,
        )
        return sse_result

    @allure.step("执行 Workflow（阻塞模式）")
    def workflow_blocking(
        self,
        inputs: Dict[str, Any],
        user: str = "pytest-user",
    ) -> httpx.Response:
        payload = {
            "inputs": inputs,
            "response_mode": "blocking",
            "user": user,
        }
        return self._client.post("/workflows/run", json=payload)

    @allure.step("执行 Workflow（SSE 流式模式）")
    def workflow_streaming(
        self,
        inputs: Dict[str, Any],
        user: str = "pytest-user",
    ) -> SSEResult:
        payload = {
            "inputs": inputs,
            "response_mode": "streaming",
            "user": user,
        }
        t0 = time.perf_counter()
        with self._client.stream("POST", "/workflows/run", json=payload) as resp:
            return parse_sse_lines(resp.status_code, resp.iter_lines(), start_time=t0)

    @allure.step("获取应用基本信息 (/info)")
    def get_app_info(self) -> httpx.Response:
        return self._client.get("/info")

    @allure.step("获取应用参数信息")
    def get_parameters(self, user: str = "pytest-user") -> httpx.Response:
        return self._client.get("/parameters", params={"user": user})
