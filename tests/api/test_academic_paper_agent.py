from __future__ import annotations

import json
import re

import allure
import httpx
import pytest

from config.settings import Settings
from core.dify_console_client import DifyConsoleClient
from core.dify_service_client import DifyServiceClient


@allure.epic("待测项目专项测试")
@allure.feature("学术论文与知网科研助手 Agent (/agents 原生模块)")
@pytest.mark.api
class TestAcademicPaperAgent:
    @pytest.fixture(scope="class")
    def paper_agent_client(self, settings: Settings, dify_available: bool) -> DifyServiceClient:
        if not dify_available:
            pytest.skip(f"Dify 服务不可达: {settings.dify_base_url}")
        if not settings.dify_paper_agent_api_key:
            pytest.skip("未配置 DIFY_PAPER_AGENT_API_KEY")
        client = DifyServiceClient(
            settings.dify_service_api_url,
            settings.dify_paper_agent_api_key,
            timeout=180.0,
        )
        yield client
        client.close()

    @allure.title("原生 Agent 元数据校验：确认为 /agents 原生模式且挂载全部五大科研能力")
    @pytest.mark.smoke
    def test_paper_agent_native_mode_and_mounted_capabilities(
        self,
        paper_agent_client: DifyServiceClient,
        console_client: DifyConsoleClient,
        settings: Settings,
    ) -> None:
        info_resp = paper_agent_client.get_app_info()
        assert info_resp.status_code == 200, info_resp.text
        info = info_resp.json()
        assert info.get("mode") == "agent"
        assert "学术论文" in str(info.get("name", ""))

        if settings.dify_paper_agent_id:
            comp_resp = console_client._client.get(f"/agent/{settings.dify_paper_agent_id}/composer")
            assert comp_resp.status_code == 200
            comp = comp_resp.json()
            assert comp.get("active_config_is_published") is True
            soul = comp["agent_soul"]
            tool_names = [t["tool_name"] for t in soul["tools"]["dify_tools"]]
            assert "search_cnki_literature" in tool_names
            assert "check_paper_plagiarism" in tool_names
            assert "detect_aigc_rate" in tool_names
            assert any(s["name"] == "academic-paper-polisher" for s in soul["config_skills"])
            assert any(f["name"] == "cnki_academic_standard_2026.md" for f in soul["config_files"])

    @allure.title("知网文献检索与 GB/T 7714 引文校验：检索大语言模型 RAG 核心期刊文献")
    @pytest.mark.sse
    @pytest.mark.smoke
    def test_paper_agent_cnki_literature_search_and_gbt7714(
        self,
        paper_agent_client: DifyServiceClient,
    ) -> None:
        sse = paper_agent_client.chat_streaming(
            query="请帮我在知网检索关于“大语言模型 RAG 幻觉抑制”的核心期刊文献，并给出可直接引用的 GB/T 7714-2015 标准参考文献格式。",
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        assert "search_cnki_literature" in sse.called_tools, f"未调用知网文献检索工具，实际: {sse.called_tools}"
        answer = sse.dify_answer_text
        allure.attach(
            json.dumps({"called_tools": sse.called_tools, "answer": answer}, ensure_ascii=False, indent=2),
            name="CNKI Literature Search Trace",
            attachment_type=allure.attachment_type.JSON,
        )
        assert "计算机学报" in answer, f"未返回知网核心期刊《计算机学报》文献: {answer}"
        assert "[J]" in answer, f"未按 GB/T 7714-2015 标准带 [J] 文献类型标识: {answer}"

    @allure.title("论文查重检测校验：触发 check_paper_plagiarism 识别知网连续 13+ 字重合标红片段")
    @pytest.mark.sse
    def test_paper_agent_plagiarism_check(self, paper_agent_client: DifyServiceClient) -> None:
        sample_paragraph = (
            "随着人工智能与深度学习技术的飞速发展，大语言模型在自然语言处理领域展现出了强大的理解与生成能力，"
            "但在专业领域知识问答中仍然面临着事实幻觉与知识更新滞后的严峻挑战。"
        )
        sse = paper_agent_client.chat_streaming(
            query=f"请帮我对下面这段论文引言做知网规则查重检测，指出总文字复制比和标红原因：\n\n{sample_paragraph}",
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        assert "check_paper_plagiarism" in sse.called_tools, f"未触发论文查重工具，实际: {sse.called_tools}"
        answer = sse.dify_answer_text
        assert any(k in answer for k in ("100%", "100.0%", "重度", "标红", "13")), f"查重报告缺少关键指标: {answer}"

    @allure.title("论文 AI 率 (AIGC) 检测校验：触发 detect_aigc_rate 识别高频 AI 套话与高风险等级")
    @pytest.mark.sse
    def test_paper_agent_aigc_rate_detection(self, paper_agent_client: DifyServiceClient) -> None:
        ai_heavy_text = (
            "综上所述，大语言模型在当今数字化时代具有重要意义。"
            "值得注意的是，它不仅能够赋能学术科研，还能成为知识管理的抓手。"
            "总而言之，其不可或缺的作用显而易见。"
        )
        sse = paper_agent_client.chat_streaming(
            query=f"请帮我检测以下段落的论文 AI 率（AIGC 疑似度），列出命中的 AI 高频连接词：\n\n{ai_heavy_text}",
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        assert "detect_aigc_rate" in sse.called_tools, f"未触发 AI 率检测工具，实际: {sse.called_tools}"
        answer = sse.dify_answer_text
        assert any(m in answer for m in ("综上所述", "值得注意的是", "赋能", "抓手")), f"未列出命中的 AI 标记词: {answer}"
        assert "%" in answer

    @allure.title("论文润色修改、降重与降 AI 率技能校验：执行 academic-paper-polisher 输出 [ACADEMIC-REVISION-REPORT]")
    @pytest.mark.sse
    def test_paper_agent_polish_and_reduce_plagiarism_ai_skill(
        self,
        paper_agent_client: DifyServiceClient,
    ) -> None:
        raw_draft = (
            "综上所述，随着人工智能与深度学习技术的飞速发展，大语言模型在自然语言处理领域展现出了强大的理解与生成能力。"
            "值得注意的是，传统的软件测试方法往往依赖人工编写测试脚本，不仅维护成本高昂，而且难以应对高频迭代的敏捷交付需求。"
        )
        sse = paper_agent_client.chat_streaming(
            query=(
                "请调用 academic-paper-polisher 技能，对下面这段高重复率且高 AI 味的论文段落进行深度学术润色、"
                f"知网降重与降 AI 率改写，并输出完整的对比报告：\n\n{raw_draft}"
            ),
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        answer = sse.dify_answer_text
        allure.attach(
            json.dumps({"called_tools": sse.called_tools, "answer": answer}, ensure_ascii=False, indent=2),
            name="Academic Polish & De-AI Skill Trace",
            attachment_type=allure.attachment_type.JSON,
        )
        assert "[ACADEMIC-REVISION-REPORT]" in answer, f"未按学术改写技能模板输出 [ACADEMIC-REVISION-REPORT]: {answer}"

    @allure.title("知网专业检索知识库 + 沙盒学术规范手册联合核查：检索算符与硕博查重/AIGC红线")
    @pytest.mark.sse
    def test_paper_agent_rag_and_sandbox_standard_manual(
        self,
        paper_agent_client: DifyServiceClient,
    ) -> None:
        sse = paper_agent_client.chat_streaming(
            query=(
                "请结合你的知识库与挂载的 cnki_academic_standard_2026.md 手册回答："
                "1) 知网专业检索规范编号是什么，主题和期刊来源的字段代码分别是什么？"
                "2) 手册标准编号是什么，硕士学位论文盲审查重合格线与 AIGC 绿色安全区阈值分别是多少？"
            ),
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        answer = sse.dify_answer_text
        assert "SU" in answer and "JN" in answer, f"未正确回答知网专业检索字段代码 SU/JN: {answer}"
        assert "CNKI-STD-2026" in answer, f"未读取沙盒手册编号 CNKI-STD-2026: {answer}"
        assert "10%" in answer and "15%" in answer, f"未准确引用硕士查重 <=10% 与 AIGC <15% 阈值: {answer}"

    @allure.title("TC-DOC-06：沙盒生成 .docx + dify-agent file upload 返回真实可下载签名链接 (HTTP 200)")
    @pytest.mark.sse
    def test_paper_agent_docx_upload_and_http_download(
        self,
        paper_agent_client: DifyServiceClient,
        settings: Settings,
    ) -> None:
        sse = paper_agent_client.chat_streaming(
            query=(
                "请在沙盒用 python-docx 生成测试文件 pytest_dl_verify.docx（正文写“自动测试下载闭环通过”），"
                "然后执行 `dify-agent file upload ./pytest_dl_verify.docx` 并把完整可点击下载链接发给我。"
            ),
            user="academic-paper-tester",
        )
        assert sse.status_code == 200
        answer = sse.dify_answer_text
        assert "<!--dify-deepseek-reasoning-->" not in answer
        assert "</think>" not in answer

        urls = re.findall(r"https?://[^\s\)\"'>]+|/files/tools/[^\s\)\"'>]+", answer)
        file_urls = [u for u in urls if "/files/tools/" in u]
        assert file_urls, f"回复中未包含真实签名下载链接 /files/tools/...，实际回复: {answer}"

        target_url = file_urls[0]
        if target_url.startswith("/"):
            target_url = f"{settings.dify_base_url.rstrip('/')}{target_url}"
        dl_resp = httpx.get(target_url, timeout=15.0, follow_redirects=True)
        assert dl_resp.status_code == 200, f"下载链接不可访问 ({dl_resp.status_code}): {target_url}"
        assert dl_resp.content[:2] == b"PK", "下载内容非有效 .docx (ZIP/PK) 文件"

    @allure.title("TC-ERR-01 & 配置参数合规性：blocking 返回 400、低温 0.25、关闭乱码 thinking 与开场白无错字")
    def test_paper_agent_streaming_only_and_tuned_config(
        self,
        paper_agent_client: DifyServiceClient,
        console_client: DifyConsoleClient,
        settings: Settings,
    ) -> None:
        blk = paper_agent_client.chat_blocking(query="测试阻塞模式约束", user="academic-paper-tester")
        assert blk.status_code == 400
        assert "streaming" in blk.text.lower()

        if settings.dify_paper_agent_id:
            comp = console_client._client.get(f"/agent/{settings.dify_paper_agent_id}/composer").json()
            soul = comp["agent_soul"]
            ms = soul["model"]["model_settings"]
            assert ms.get("temperature") == 0.25
            assert ms.get("thinking") is False
            opening = str((soul.get("app_features") or {}).get("opening_statement") or "")
            assert "资讯" not in opening
            assert len((soul.get("app_features") or {}).get("suggested_questions") or []) >= 3
