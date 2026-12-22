from __future__ import annotations

import json
import pathlib
import subprocess

import allure
import httpx
import pytest


@allure.epic("待测项目专项测试")
@allure.feature("L1：学术科研工具接口与 .docx 排版安全红线单元测试")
@pytest.mark.api
class TestAcademicToolsAndDocxGuardrails:
    BASE_URL = "http://127.0.0.1:18000"

    @pytest.fixture(scope="class")
    def tools_client(self) -> httpx.Client:
        try:
            r = httpx.get(f"{self.BASE_URL}/health", timeout=3.0)
            if r.status_code != 200:
                pytest.skip("本地 18000 学术工具服务未就绪")
        except httpx.HTTPError:
            pytest.skip("本地 18000 学术工具服务不可达")
        client = httpx.Client(base_url=self.BASE_URL, timeout=15.0)
        yield client
        client.close()

    @allure.title("TC-LIT-02/03：多源学术文献并发检索、CSSCI 级别过滤与 GB/T 7714 引文校验")
    @pytest.mark.smoke
    def test_multi_source_literature_search_and_filter(self, tools_client: httpx.Client) -> None:
        resp = tools_client.get(
            "/tools/paper/cnki/search",
            params={"keyword": "SpringBoot elderly smart learning", "year_from": 2021},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["citation_standard"] == "GB/T 7714-2015"
        assert "CrossRef" in body["sources_queried"] and "OpenAlex" in body["sources_queried"]
        assert body["total_cnki_matched"] >= 1
        assert all("[J]" in p["gbt7714_citation"] for p in body["cnki_papers"])

        cssci_resp = tools_client.get(
            "/tools/paper/cnki/search",
            params={"keyword": "AIGC 参考文献", "journal_level": "CSSCI", "year_from": 2024},
        )
        assert cssci_resp.status_code == 200
        for p in cssci_resp.json()["cnki_papers"]:
            assert any("CSSCI" in tag.upper() for tag in p["indexing"])
            assert int(p["year"]) >= 2024

    @allure.title("TC-PLG-01/02/03/04：知网 13 字规则查重、稿件内部自重复、改写对比与空文本边界")
    def test_plagiarism_13char_self_dup_and_boundary(self, tools_client: httpx.Client) -> None:
        # 1. 内部自重复检测
        dup_text = (
            "系统整体用例如图3-1所示，包含老年用户端与管理员端两大核心功能模块。"
            "系统整体用例如图3-1所示，包含老年用户端与管理员端两大核心功能模块。"
        )
        r_dup = tools_client.post("/tools/paper/plagiarism/check", json={"text": dup_text})
        assert r_dup.status_code == 200
        d_dup = r_dup.json()
        assert len(d_dup["internal_self_duplicates"]) >= 1
        assert d_dup["internal_self_dup_percent"] > 0

        # 2. custom_reference 改写前后精准对比
        r_ref = tools_client.post(
            "/tools/paper/plagiarism/check",
            json={
                "text": "本系统采用前后端分离架构实现了适老化语音朗读与智能问答功能。",
                "custom_reference": "本系统采用前后端分离架构实现了适老化语音朗读与智能问答功能。",
            },
        )
        assert r_ref.status_code == 200
        assert r_ref.json()["total_similarity_percent"] == 100.0

        # 3. 空文本边界不报错
        r_empty = tools_client.post("/tools/paper/plagiarism/check", json={"text": "   "})
        assert r_empty.status_code == 200
        assert r_empty.json()["total_similarity_percent"] == 0.0

    @allure.title("TC-AI-01/02：高 AI 味模板文本与人类实证学术文本的 AIGC 率区分度校验")
    def test_aigc_high_vs_human_distinction(self, tools_client: httpx.Client) -> None:
        ai_text = (
            "综上所述，在当今数字化时代大语言模型具有重要意义。"
            "值得注意的是，它不仅能够赋能学术科研，还能成为知识管理的抓手。"
            "总而言之，其不可或缺的作用显而易见。"
        )
        human_text = (
            "实验选取 2025 年采集的 120 份老年用户日志[1]。"
            "对比结果显示，引入缓存后接口 P99 延迟由 480.5ms 降至 142.3ms（p < 0.01）。"
            "这一改进对弱网环境尤为关键。"
        )
        r_ai = tools_client.post("/tools/paper/aigc/detect", json={"text": ai_text}).json()
        r_hm = tools_client.post("/tools/paper/aigc/detect", json={"text": human_text}).json()
        assert r_ai["estimated_ai_rate_percent"] >= 60.0
        assert len(r_ai["detected_ai_markers"]) >= 4
        assert r_hm["estimated_ai_rate_percent"] < r_ai["estimated_ai_rate_percent"]

    @allure.title("TC-DOC-01~05/07：沙盒 .docx 全文体检与 6 项排版/角标/不覆盖原文件硬性红线校验")
    @pytest.mark.smoke
    def test_sandbox_docx_processor_guardrails(self) -> None:
        script_path = (
            pathlib.Path(__file__).resolve().parents[2]
            / "agent"
            / "skills"
            / "academic_paper_polisher_skill"
            / "scripts"
            / "docx_paper_processor.py"
        )
        assert script_path.exists()

        # 复制最新脚本到沙盒执行全套红线验证并清理临时文件
        subprocess.run(
            ["docker", "cp", str(script_path), "docker-local_sandbox-1:/tmp/test_docx_proc.py"],
            check=True,
        )
        verify_code = r"""
import docx, json, subprocess, hashlib, pathlib
from docx.shared import Pt, Cm
from docx.oxml.ns import qn

d = docx.Document()
d.add_heading('第一章 绪论', level=1)
p1 = d.add_paragraph()
p1.paragraph_format.first_line_indent = Cm(0.74)
r1 = p1.add_run('综上所述，随着人工智能与深度学习技术的飞速发展，大语言模型展现出了强大的理解与生成能力[1]。')
r1.font.name = 'Times New Roman'
r1.font.size = Pt(12)
r1._element.rPr.rFonts.set(qn('w:eastAsia'), '宋体')
d.add_paragraph('系统整体用例如图3-1所示，包含老年用户端与管理员端两大模块。')
d.add_paragraph('系统整体用例如图3-1所示，包含老年用户端与管理员端两大模块。')
d.add_paragraph('图3-4AI数字陪伴模块用例图')
d.add_paragraph('本课题......')
d.add_heading('参考文献', level=1)
d.add_paragraph('[1]杜鹏,安瑞霞.数字鸿沟研究[J].人口与经济,2022,(04):78-91.')
d.save('/tmp/pytest_sample.docx')
orig_md5 = hashlib.md5(pathlib.Path('/tmp/pytest_sample.docx').read_bytes()).hexdigest()

# 1. inspect 精简输出与多类问题识别
ins = json.loads(subprocess.check_output(['python3', '/tmp/test_docx_proc.py', 'inspect', '--input', '/tmp/pytest_sample.docx'], text=True))
assert 'paragraphs' not in ins, 'inspect stdout 不应包含完整 paragraphs 以免撑爆 Token'
issue_types = {i['type'] for i in ins['detected_issues']}
assert 'AIGC_HIGH_RISK' in issue_types
assert 'DUPLICATE_PARAGRAPH' in issue_types
assert 'CAPTION_FORMAT_ISSUE' in issue_types
assert 'UNFINISHED_PLACEHOLDER' in issue_types
assert 'GBT7714_FORMAT_ISSUE' in issue_types
assert pathlib.Path(ins['full_cache_path']).exists()

# 2. 红线 1：禁止覆盖原文件
edits_same = {'edits': [{'paragraph_index': 4, 'new_text': '图3-4 AI数字陪伴模块用例图'}]}
pathlib.Path('/tmp/pytest_edits.json').write_text(json.dumps(edits_same, ensure_ascii=False), encoding='utf-8')
p_same = subprocess.run(['python3', '/tmp/test_docx_proc.py', 'apply', '--input', '/tmp/pytest_sample.docx', '--edits', '/tmp/pytest_edits.json', '--output', '/tmp/pytest_sample.docx'], capture_output=True, text=True)
assert p_same.returncode != 0, '覆盖原文件必须被拦截'

# 3. 红线 2/3/5：拦截改标题、拦截丢 [1] 角标、正常保样式改写并生成字数预警
edits_mix = {'edits': [
    {'paragraph_index': 0, 'new_text': '非法修改标题'},
    {'paragraph_index': 1, 'new_text': '故意丢掉角标的改写文本，应当被拦截。'},
    {'paragraph_index': 4, 'new_text': '图3-4 AI数字陪伴模块用例图（此处额外补充一大段用于触发超过百分之二十字数波动预警的说明文本）'},
    {'paragraph_index': 7, 'new_text': '[1]杜鹏,安瑞霞.数字鸿沟研究[J].人口与经济,2022(4):78-91.'},
]}
pathlib.Path('/tmp/pytest_edits.json').write_text(json.dumps(edits_mix, ensure_ascii=False), encoding='utf-8')
app = json.loads(subprocess.check_output(['python3', '/tmp/test_docx_proc.py', 'apply', '--input', '/tmp/pytest_sample.docx', '--edits', '/tmp/pytest_edits.json', '--output', '/tmp/pytest_sample_out.docx'], text=True))
assert app['blocked_count'] == 2, app
assert app['applied_count'] == 2, app
assert len(app['layout_warnings']) >= 1, app

# 4. 正常保留 [1] 角标修改 P1 并校验字体/字号/缩进保真
edits_ok = {'edits': [{'paragraph_index': 1, 'new_text': '近年深度神经网络与大语言模型在语义理解任务上取得显著进展[1]。'}]}
pathlib.Path('/tmp/pytest_edits.json').write_text(json.dumps(edits_ok, ensure_ascii=False), encoding='utf-8')
app2 = json.loads(subprocess.check_output(['python3', '/tmp/test_docx_proc.py', 'apply', '--input', '/tmp/pytest_sample.docx', '--edits', '/tmp/pytest_edits.json', '--output', '/tmp/pytest_sample_out2.docx'], text=True))
assert app2['applied_count'] == 1
out_doc = docx.Document('/tmp/pytest_sample_out2.docx')
p1_out = out_doc.paragraphs[1]
assert round(p1_out.paragraph_format.first_line_indent.cm, 2) == 0.74
assert p1_out.runs[0]._element.rPr.rFonts.get(qn('w:eastAsia')) == '宋体'
assert p1_out.runs[0].font.size.pt == 12.0
assert hashlib.md5(pathlib.Path('/tmp/pytest_sample.docx').read_bytes()).hexdigest() == orig_md5

# 5. 非 .docx 后缀拦截
p_bad = subprocess.run(['python3', '/tmp/test_docx_proc.py', 'inspect', '--input', '/tmp/fake.doc'], capture_output=True, text=True)
assert p_bad.returncode != 0
print('ALL_GUARDRAILS_VERIFIED')
"""
        try:
            res = subprocess.run(
                ["docker", "exec", "docker-local_sandbox-1", "python3", "-c", verify_code],
                capture_output=True,
                text=True,
                timeout=30,
            )
            assert res.returncode == 0, f"STDOUT: {res.stdout}\nSTDERR: {res.stderr}"
            assert "ALL_GUARDRAILS_VERIFIED" in res.stdout
        finally:
            subprocess.run(
                [
                    "docker", "exec", "-u", "0", "docker-local_sandbox-1",
                    "rm", "-f",
                    "/tmp/test_docx_proc.py", "/tmp/pytest_sample.docx",
                    "/tmp/pytest_sample_out.docx", "/tmp/pytest_sample_out2.docx",
                    "/tmp/pytest_edits.json",
                ],
                check=False,
            )
