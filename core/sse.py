from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional


@dataclass
class SSEResult:
    """封装 SSE 流式接口的完整解析结果，便于断言事件顺序、完整文本和首字延迟(TTFT)。"""

    status_code: int
    events: List[Dict[str, Any]] = field(default_factory=list)
    raw_lines: List[str] = field(default_factory=list)
    ttft_ms: Optional[float] = None
    total_ms: float = 0.0
    done_received: bool = False

    @property
    def event_names(self) -> List[str]:
        return [str(ev.get("event")) for ev in self.events if "event" in ev]

    @property
    def dify_answer_text(self) -> str:
        """拼接 Dify Service API (chat-messages) 的流式回答文本（兼容原生 Agent 与 Chatflow）。"""
        agent_parts: List[str] = []
        msg_parts: List[str] = []
        for ev in self.events:
            ev_type = ev.get("event")
            if ev_type == "agent_message":
                agent_parts.append(str(ev.get("answer", "")))
            elif ev_type == "message":
                msg_parts.append(str(ev.get("answer", "")))
        if agent_parts:
            return "".join(agent_parts)
        return "".join(msg_parts)

    @property
    def openai_content_text(self) -> str:
        """拼接 OpenAI 兼容接口的流式 delta.content 片段。"""
        parts: List[str] = []
        for ev in self.events:
            choices = ev.get("choices") or []
            if choices and isinstance(choices[0], dict):
                delta = choices[0].get("delta") or {}
                if "content" in delta and delta["content"] is not None:
                    parts.append(str(delta["content"]))
        return "".join(parts)

    @property
    def conversation_id(self) -> Optional[str]:
        for ev in self.events:
            if ev.get("conversation_id"):
                return str(ev["conversation_id"])
        return None

    @property
    def workflow_outputs(self) -> Dict[str, Any]:
        for ev in reversed(self.events):
            if ev.get("event") == "workflow_finished":
                data = ev.get("data") or {}
                return data.get("outputs") or {}
        return {}

    @property
    def agent_thoughts(self) -> List[Dict[str, Any]]:
        """提取旧版 agent_thought 或新版 Chatflow Agent 节点的 agent_log 事件。"""
        return [ev for ev in self.events if ev.get("event") in ("agent_thought", "agent_log")]

    @property
    def called_tools(self) -> List[str]:
        """提取本次 Agent 执行过程中实际调用过的工具名称列表（兼容旧版与新版 Agent 节点）。"""
        tools: List[str] = []
        for ev in self.agent_thoughts:
            if ev.get("event") == "agent_thought":
                raw_tool = str(ev.get("tool") or "").strip()
                for name in [t.strip() for t in raw_tool.split(";") if t.strip()]:
                    if name not in tools:
                        tools.append(name)
            elif ev.get("event") == "agent_log":
                data = ev.get("data") or {}
                label = str(data.get("label") or "").strip()
                if label.startswith("CALL "):
                    name = label[len("CALL ") :].strip()
                    if name and name not in tools:
                        tools.append(name)
                nested = data.get("data") or {}
                out = nested.get("output") if isinstance(nested, dict) else None
                if isinstance(out, dict) and out.get("tool_call_name"):
                    name = str(out["tool_call_name"]).strip()
                    if name and name not in tools:
                        tools.append(name)
        return tools


def parse_sse_lines(
    status_code: int,
    lines: Iterable[str],
    start_time: Optional[float] = None,
) -> SSEResult:
    """解析标准 Server-Sent Events (data: {...}) 行流并统计 TTFT 与总耗时。"""
    t0 = start_time if start_time is not None else time.perf_counter()
    result = SSEResult(status_code=status_code)

    for line in lines:
        stripped = line.strip()
        if not stripped:
            continue
        result.raw_lines.append(stripped)

        if not stripped.startswith("data:"):
            continue

        payload_str = stripped[len("data:") :].strip()
        if not payload_str:
            continue
        if payload_str == "[DONE]":
            result.done_received = True
            break

        try:
            event_obj = json.loads(payload_str)
        except json.JSONDecodeError:
            continue

        if result.ttft_ms is None:
            result.ttft_ms = round((time.perf_counter() - t0) * 1000, 2)
        result.events.append(event_obj)

    result.total_ms = round((time.perf_counter() - t0) * 1000, 2)
    return result
