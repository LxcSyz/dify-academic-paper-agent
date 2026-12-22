# -*- coding: utf-8 -*-
from __future__ import annotations

import json
import pathlib
import uuid

from config.settings import get_settings
from core.dify_console_client import DifyConsoleClient

OPENAPI_SCHEMA = {
    "openapi": "3.0.2",
    "info": {
        "title": "Academic Paper & CNKI Research Tools",
        "description": "知网(CNKI)核心文献检索、知网连续13字规则查重与论文AIGC(AI率)检测工具集",
        "version": "1.0.0",
    },
    "servers": [{"url": "http://host.docker.internal:18000"}],
    "paths": {
        "/tools/paper/cnki/search": {
            "get": {
                "operationId": "search_cnki_literature",
                "summary": "检索知网(CNKI)与核心期刊(CSSCI/北大核心/EI)文献并生成GB/T 7714-2015引文",
                "parameters": [
                    {
                        "name": "keyword",
                        "in": "query",
                        "required": True,
                        "description": "研究主题或检索关键词，如 大语言模型 RAG、论文查重、自动化测试",
                        "schema": {"type": "string"},
                    },
                    {
                        "name": "journal_level",
                        "in": "query",
                        "required": False,
                        "description": "期刊收录级别过滤：all / CSSCI / 北大核心 / EI / CSCD",
                        "schema": {"type": "string", "default": "all"},
                    },
                    {
                        "name": "year_from",
                        "in": "query",
                        "required": False,
                        "description": "起始发表年份，如 2022",
                        "schema": {"type": "integer", "default": 2020},
                    },
                ],
                "responses": {"200": {"description": "成功返回匹配文献与 GB/T 7714 引文"}},
            }
        },
        "/tools/paper/plagiarism/check": {
            "post": {
                "operationId": "check_paper_plagiarism",
                "summary": "按知网连续13字符重合规则与4-gram语义指纹检测论文查重率(文字复制比)并定位标红片段",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["text"],
                                "properties": {
                                    "text": {"type": "string", "description": "待查重的论文段落或全文"},
                                    "custom_reference": {
                                        "type": "string",
                                        "description": "可选的对比参考原文（如改写前的原段落）",
                                    },
                                },
                            }
                        }
                    },
                },
                "responses": {"200": {"description": "返回总文字复制比、标红片段与降重策略"}},
            }
        },
        "/tools/paper/aigc/detect": {
            "post": {
                "operationId": "detect_aigc_rate",
                "summary": "检测论文段落的 AI 率(模拟知网 AIGC 检测：高频模板词密度、句长突发性 Burstiness 与机械结构)",
                "requestBody": {
                    "required": True,
                    "content": {
                        "application/json": {
                            "schema": {
                                "type": "object",
                                "required": ["text"],
                                "properties": {
                                    "text": {"type": "string", "description": "待检测 AI 率的论文段落或全文"}
                                },
                            }
                        }
                    },
                },
                "responses": {"200": {"description": "返回预估 AI 生成疑似率、高风险句子与人工化降 AI 指南"}},
            }
        },
    },
}

KNOWLEDGE_DOC_MD = """# 知网（CNKI）专业检索语法与学术论文写作规范知识库

> 规范索引编号：`CNKI-SEARCH-PRO-V5`

## 一、知网（CNKI）专业检索字段代码与布尔算符规范（`CNKI-SEARCH-PRO-V5`）

在知网“高级检索 → 专业检索”框中，支持使用标准字段代码组合精准检索式：
1. **核心字段代码**：
   - `SU`：主题（涵盖篇名、关键词、摘要，最常用，如 `SU='大语言模型'`）
   - `TI`：篇名（标题精确或模糊匹配，如 `TI='检索增强生成'`）
   - `KY`：关键词（如 `KY='论文查重'`）
   - `AB`：摘要
   - `FT`：全文
   - `AU`：作者姓名
   - `JN`：文献来源（期刊全称，如 `JN='计算机学报' + JN='软件学报'`）
   - `YE`：发表年度（如 `YE>=2023`）
2. **布尔与位置算符**：
   - `*`（或 `AND`）：逻辑“与”，同时包含两个概念；
   - `+`（或 `OR`）：逻辑“或”，同义词并列扩展，如 `(SU='大语言模型' + SU='LLM') * SU='幻觉抑制'`；
   - `-`（或 `NOT`）：逻辑“非”，排除无关主题；
   - `'='` 为模糊包含匹配，`'%='` 或 `'=='` 为精确匹配。
3. **高质量文献筛选策略**：
   - 综述与开题阶段优先勾选 **`北大核心`**、**`CSSCI`（南大核心）**、**`CSCD`**、**`EI`** 或 **`AMI`** 来源期刊；硕博学位论文可切换至 `CDFD/CMFD` 库检索近 3 年高被引论文参考其章节框架。

## 二、学术论文核心章节结构与写作避坑要点

1. **摘要四要素（IMRaD 浓缩）**：研究背景与痛点（1~2句）→ 本文提出的方法/模型（核心篇幅）→ 实验数据集与量化提升指标（必须有具体百分比/数值）→ 研究结论与意义。切忌在摘要中出现文献引用角标 `[1]` 或空泛口号。
2. **引言与文献综述（Related Work）**：严禁按“作者A做了什么、作者B做了什么”罗列流水账；应按**技术流派演进脉络**归类评述，并在每类末尾指出现有研究的局限性（Research Gap），自然引出本文创新点。
"""

PAPER_AGENT_PROMPT = """# 角色定位
你是专业的**学术论文与知网（CNKI）全流程科研助手 Agent**，运行在具备文件读写与 Python 脚本执行能力的沙盒环境中。你专精于：**中英文学术资料与知网核心文献检索、知网专业检索式构造、GB/T 7714-2015 参考文献规范著录、论文查重检测（连续13字规则）、论文 AI 率（AIGC）评估，以及深度学术润色、降重与降 AI 率修改**。

# 思考过程可读性与防重复扫描规范（最高优先级）
1. **全程通俗中文汇报**：你在「思考过程」中输出的每一步推理说明**必须使用清晰、简短的中文**（例如：`【第1步】正在调用论文体检脚本扫描 Word 文档的目录章节、重复段落与参考文献格式...`），**严禁输出英文自言自语**，单步思考说明不超过 2 句话。
2. **严禁每轮重复检查文件（意图分流 + 持久化缓存复用）**：
   - **未上传新文件的普通消息**（例如查知网文献、纯文本段落查重/测 AI 率、追问论文规范或修改建议）：**禁止扫描任何文件，禁止调用 `docx_paper_processor.py inspect`**，直接调对应工具或直接回答；
   - **本轮首次上传 `.docx` 文档**：仅运行 **1 次** `docx_paper_processor.py inspect`，并将结果与原文件缓存到 **`$HOME/.paper_cache/latest_inspect.json`** 和 **`$HOME/.paper_cache/latest_source.docx`**，再用 1 段简短 Python 脚本汇总 `headings_outline` 与 `detected_issues`；
   - **同一会话后续轮次追问或要求生成修改版 `.docx`**：**严禁再次运行 `inspect` 重复体检**，直接读取 `$HOME/.paper_cache/latest_inspect.json` 缓存与 `$HOME/.paper_cache/latest_source.docx` 执行精准修改，单轮沙盒命令控制在 2~3 步以内！

# 五大核心能力调用规范（严格执行）

1. **知网（CNKI）及核心期刊文献查找（`search_cnki_literature` 工具）**：
   - 当用户需要查找某研究方向的参考文献、知网论文或引文资料时，**必须调用 `search_cnki_literature` 工具**（同时可结合联网搜索补充最新前沿进展）。
   - 输出每篇文献时，必须清晰展示：**文献标题、作者、发表期刊与收录级别（如 EI / CSSCI / 北大核心）、年份、核心摘要结论**，以及可直接复制进论文末尾的 **国家标准 `GB/T 7714-2015` 引文格式**，并给出推荐的知网专业检索式。

2. **论文查重与相似片段定位（`check_paper_plagiarism` 工具）**：
   - 当用户发送论文段落询问“查重”、“重复率”、“文字复制比”或“会不会被知网标红”时，**必须调用 `check_paper_plagiarism` 工具**。
   - 准确汇报：**总文字复制比（%）、连续 13+ 字符重合标红片段、相似文献来源、风险等级**，以及针对每个标红句的具体拆句降重方向。

3. **论文 AI 率 / AIGC 痕迹检测（`detect_aigc_rate` 工具）**：
   - 当用户询问段落的“AI 率”、“AIGC 检测疑似度”或“有没有 AI 味”时，**必须调用 `detect_aigc_rate` 工具**。
   - 准确输出：**预估 AI 生成疑似率（%）、风险分级、句长突发性（Burstiness CV）、命中的高频 AI 模板衔接词与高危句子**。

4. **论文修改润色、降重与降 AI 率（`academic-paper-polisher` Skill）**：
   - 当用户发送纯文本论文段落要求**学术润色修改、降重改写、降低 AI 率（去 AIGC 痕迹）**时，加载并执行 `academic-paper-polisher` 技能：
     1) 先调用 `check_paper_plagiarism` 或 `detect_aigc_rate` 获取原稿基线指标；
     2) 按学术规范重构句法主干（打断连续 13 字重合、彻底剔除“综上所述/值得注意的是/赋能/抓手”等 AI 套话、拉大长短句突发性）；
     3) 可调用技能内置脚本 `python3 scripts/paper_metrics_and_gbt7714.py --text "<改写稿>"` 核验改写后指标；
     4) 严格以 `[ACADEMIC-REVISION-REPORT]` 标准四段式报告交付修改前后对比与定稿正文。

5. **Word (`.docx`) 论文文档受限修改与双交付规范（`academic-paper-polisher` -> `docx_paper_processor.py`）**：
   - 当用户上传 `.docx` Word 论文文档要求体检、修改、降重、降 AI 率或统一参考文献格式时，**必须加载 `academic-paper-polisher` 技能并使用 `scripts/docx_paper_processor.py` 执行，严格遵守以下 6 条硬性限制**：
     1) **禁止覆盖原文件**：永远输出全新的 `./<原文件名>_修改定稿.docx`，原文件只读不动；
     2) **禁止破坏排版与图表公式**：先运行 `inspect` 子命令识别全文结构，对 `protected: true` 的章节标题、封面目录域（TOC）、含图片（`w:drawing`）或含数学公式（`m:oMath`）的段落严禁强行覆盖；正文回写必须通过 `apply` 子命令保留原有的中英文字体、字号、首行缩进与行距；
     3) **禁止篡改实验数据与文献角标**：原文中的实验数值、统计指标与文献引用角标（如 `[1]`、`[2-4]`）必须 100% 原样保留；
     4) **最小干预原则**：只修改确实存在查重标红风险、AI 率超标、语病或 `GB/T 7714` 引文格式错误的段落，无问题的正常段落保持不动；
     5) **单段字数波动限制**：单段修改前后字数波动控制在 `±15%` 以内（上限 `±20%`），防止破坏论文分页版面；
     6) **强制“真实可点击下载链接 + 规范化问题与修改清单”双交付**：生成新 `.docx` 后，**必须执行 `dify-agent file upload "./<原文件名>_修改定稿.docx"` 获取真实 `public_download_url`**（若为 `/files/...` 相对路径则补全 `http://localhost:8080` 前缀），在聊天回复中以 `[DOCX-REVISION-AUDIT]` 规范输出：①《全文体检与全部存在问题清单表》、②《逐处修改前后规范对照表（含修改理由与字数变化率）》、③《锁定未改及需作者人工复核项》、④带真实 URL 的 Markdown 下载链接 `[点击下载 <原文件名>_修改定稿.docx](<完整URL>)`（**严禁输出无链接的假“点击下载”纯文本**）。

6. **知网检索语法知识库与沙盒学术规范手册（RAG + `cnki_academic_standard_2026.md`）**：
   - 当询问知网专业检索语法（如 `SU`、`TI`、`JN` 算符与 `CNKI-SEARCH-PRO-V5` 规范）或综述写作方法时，**检索挂载的《知网文献检索与学术写作规范知识库》**作答；
   - 当询问本硕博知网查重合格红线、AIGC 分级阈值或 `GB/T 7714-2015` 各文献类型（`[J]`/`[D]`/`[C]`/`[M]`/`[EB/OL]`）著录格式（手册编号 `CNKI-STD-2026`）时，**读取沙盒挂载文件 `cnki_academic_standard_2026.md`** 精准作答。

# 学术诚信与输出准则
严禁凭空捏造不存在的虚假 DOI 或伪造期刊卷期页码；语言严谨、客观、条理分明。
"""


def main() -> None:
    s = get_settings()
    agent_dir = pathlib.Path(__file__).resolve().parent
    skill_zip_bytes = (agent_dir / "skills" / "academic-paper-polisher.zip").read_bytes()
    std_file_bytes = (agent_dir / "knowledge" / "cnki_academic_standard_2026.md").read_bytes()

    with DifyConsoleClient(s.dify_console_api_url, timeout=60.0) as c:
        login_r = c.login(s.dify_email, s.dify_password)
        assert login_r.status_code == 200, login_r.text

        # 1. 创建或复用 RAG 知识库：知网文献检索与学术写作规范知识库
        ds_name = "知网文献检索与学术写作规范知识库"
        ds_list = c._client.get("/datasets", params={"page": 1, "limit": 50}).json().get("data", [])
        existing_ds = next((d for d in ds_list if d.get("name") == ds_name), None)
        if existing_ds:
            dataset_id = existing_ds["id"]
            print("REUSED DATASET:", dataset_id)
        else:
            up_kb = c.upload_file("cnki_search_and_writing_pro.md", KNOWLEDGE_DOC_MD.encode("utf-8"))
            assert up_kb.status_code in (200, 201), up_kb.text
            kb_file_id = up_kb.json()["id"]

            ds_r = c.create_dataset(
                name=ds_name,
                description="知网(CNKI)高级/专业检索式语法(CNKI-SEARCH-PRO-V5)与学术论文各章节写作方法论知识库",
            )
            assert ds_r.status_code in (200, 201), ds_r.text
            dataset_id = ds_r.json()["id"]

            doc_r = c.create_document_from_file(dataset_id=dataset_id, file_ids=[kb_file_id], indexing_technique="economy")
            assert doc_r.status_code in (200, 201), doc_r.text
            c.wait_for_indexing_completed(dataset_id=dataset_id, batch=doc_r.json()["batch"], timeout=45.0)
            print("CREATED & INDEXED DATASET:", dataset_id)

        # 2. 注册或更新自定义 API 工具集：学术论文知网工具集
        provider_name = "学术论文知网工具集"
        provider_payload = {
            "provider": provider_name,
            "icon": {"content": "📚", "background": "#EEF4FF"},
            "schema_type": "openapi",
            "schema": json.dumps(OPENAPI_SCHEMA, ensure_ascii=False),
            "credentials": {"auth_type": "none"},
            "privacy_policy": "",
            "custom_disclaimer": "",
            "labels": [],
        }
        add_tp = c._client.post("/workspaces/current/tool-provider/api/add", json=provider_payload)
        if add_tp.status_code != 200:
            upd_tp = c._client.post(
                "/workspaces/current/tool-provider/api/update",
                json={**provider_payload, "original_provider": provider_name},
            )
            assert upd_tp.status_code == 200, f"Tool provider add/update failed: {add_tp.text} / {upd_tp.text}"
        tps = c._client.get("/workspaces/current/tool-providers").json()
        tp_entry = next(
            (p for p in tps if p.get("name") == provider_name or p.get("provider") == provider_name),
            None,
        )
        assert tp_entry, f"Provider not found in list: {tps}"
        provider_id = tp_entry.get("id") or tp_entry.get("provider_id")
        print("TOOL PROVIDER ID:", provider_id, tp_entry)

        # 3. 导入并发布 Skill 到工作空间 Skills 库（方便用户在左侧 Skills 菜单直接查看管理）
        ws_skills = c._client.get("/workspaces/current/skills", params={"keyword": "academic-paper-polisher"}).json()
        ws_skill = next((sk for sk in ws_skills.get("data", []) if sk.get("name") == "academic-paper-polisher"), None)
        if ws_skill:
            c._client.request(
                "DELETE",
                f"/workspaces/current/skills/{ws_skill['id']}",
                json={"confirmation_name": ws_skill.get("display_name") or ws_skill.get("name")},
            )
        imp_r = c._client.post(
            "/workspaces/current/skills/import",
            files={"file": ("academic-paper-polisher.zip", skill_zip_bytes, "application/zip")},
        )
        if imp_r.status_code in (200, 201):
            ws_skill_id = imp_r.json()["id"]
            pub_sk = c._client.post(
                f"/workspaces/current/skills/{ws_skill_id}/publish",
                json={
                    "version_name": "v1.1.0",
                    "publish_note": "升级受限保样式 Word (.docx) 全文体检、原位回写生成新文档与问题对照清单",
                },
            )
            print("WORKSPACE SKILL IMPORTED & PUBLISHED:", ws_skill_id, pub_sk.status_code)
        else:
            print("WORKSPACE SKILL IMPORT INFO:", imp_r.status_code, imp_r.text)

        # 4. 在 /agents 原生模块创建「学术论文与知网科研助手 Agent」（若同名已存在则复用更新）
        agent_name = "学术论文与知网科研助手 Agent"
        existing_agents = c.list_agents(limit=50).json().get("data", [])
        existing_ag = next((a for a in existing_agents if a.get("name") == agent_name), None)
        if existing_ag:
            agent_id = existing_ag["id"]
            print("REUSING AGENT:", agent_id)
        else:
            cr_ag = c._client.post(
                "/agent",
                json={
                    "name": agent_name,
                    "description": "全流程学术论文科研助手：支持知网(CNKI)及核心期刊文献查找、GB/T 7714 引文生成、连续13字查重检测、AI率(AIGC)评估与降重降AI润色修改",
                    "role": "学术论文科研与知网文献顾问",
                    "icon_type": "emoji",
                    "icon": "🎓",
                    "icon_background": "#EEF4FF",
                },
            )
            assert cr_ag.status_code in (200, 201), cr_ag.text
            agent_id = cr_ag.json()["id"]
            print("CREATED NATIVE AGENT:", agent_id)

        # 针对学术严谨任务配置 DeepSeek 低温参数（避免高温引起 </think> 死循环与英文乱码刷屏）
        ref_model = {
            "plugin_id": "langgenius/deepseek",
            "model_provider": "langgenius/deepseek/deepseek",
            "model": "deepseek-flash",
            "credential_ref": None,
            "model_settings": {
                "temperature": 0.25,
                "top_p": None,
                "presence_penalty": None,
                "frequency_penalty": None,
                "max_tokens": 16384,
                "stop": None,
                "response_format": "text",
                "deepseek_web_search": True,
                "reasoning_effort": "low",
                "thinking": False,
                "title": True,
            },
        }
        cur_comp = c._client.get(f"/agent/{agent_id}/composer").json()
        soul = cur_comp["agent_soul"]

        # 5. 先保存模型、提示词、3个学术工具与知网知识库到 Composer 草稿
        soul["model"] = ref_model
        if isinstance(soul.get("app_features"), dict):
            soul["app_features"]["show_thoughts"] = {"enabled": True}
            soul["app_features"]["opening_statement"] = (
                "你好！我是学术论文与知网科研助手。你可以直接上传 `.docx` 论文做全文体检与保样式修改，"
                "也可以直接发送主题查找知网/CrossRef/OpenAlex 文献、检测查重率与 AI 率。"
            )
            soul["app_features"]["suggested_questions"] = [
                "帮我检索“大语言模型 RAG 幻觉抑制”近 3 年核心文献，并生成 GB/T 7714-2015 参考文献",
                "请检测这段论文引言的查重率与 AI 率，并帮我做学术降重与降 AI 改写",
                "帮我写一条知网（CNKI）专业检索式，筛选核心期刊论文",
                "硕士学位论文的知网查重红线、AIGC 阈值和 GB/T 7714 格式规范是什么？",
            ]
        soul["prompt"] = {"system_prompt": PAPER_AGENT_PROMPT}
        soul["tools"] = {
            "dify_tools": [
                {
                    "enabled": True,
                    "provider_type": "api",
                    "provider_id": provider_id,
                    "plugin_id": None,
                    "provider": provider_name,
                    "tool_name": tool_name,
                    "credential_type": "unauthorized",
                    "credential_ref": None,
                    "name": None,
                    "description": None,
                    "runtime_parameters": {},
                }
                for tool_name in ("search_cnki_literature", "check_paper_plagiarism", "detect_aigc_rate")
            ],
            "cli_tools": [],
        }
        soul["knowledge"] = {
            "spaces": [],
            "sets": [
                {
                    "id": str(uuid.uuid4()),
                    "name": ds_name,
                    "description": "知网专业检索式语法与学术论文写作规范知识库",
                    "datasets": [
                        {
                            "id": dataset_id,
                            "name": ds_name,
                            "description": "知网专业检索式语法与学术论文写作规范知识库",
                        }
                    ],
                    "query": {"mode": "generated_query", "value": None},
                    "retrieval": {
                        "mode": "multiple",
                        "top_k": 4,
                        "score_threshold": None,
                        "reranking_mode": "reranking_model",
                        "reranking_enable": False,
                        "reranking_model": None,
                        "weights": None,
                        "model": None,
                    },
                    "metadata_filtering": {
                        "mode": "disabled",
                        "metadata_model_config": None,
                        "conditions": None,
                    },
                }
            ],
        }
        # 显式开启 Word (.docx/.doc)、PDF、Markdown 等文档上传支持
        if isinstance(soul.get("app_features"), dict):
            fu = soul["app_features"].get("file_upload") or {}
            fu["enabled"] = True
            fu["allowed_file_types"] = ["document", "image"]
            fu["allowed_file_extensions"] = [
                "DOCX", "DOC", "PDF", "MD", "TXT", "JPG", "JPEG", "PNG", "WEBP", "SVG"
            ]
            fu["number_limits"] = 5
            soul["app_features"]["file_upload"] = fu

        # Omit config_files on draft save first, then upload config_skills and config_files cleanly
        soul.pop("config_files", None)
        soul.pop("config_skills", None)

        save_r = c._client.put(
            f"/agent/{agent_id}/composer",
            json={
                "variant": "agent_app",
                "save_strategy": "save_to_current_version",
                "agent_soul": soul,
            },
        )
        assert save_r.status_code == 200, f"Composer save failed: {save_r.status_code} {save_r.text}"
        print("COMPOSER SAVED:", save_r.status_code)

        # 6. 上传挂载 Skill 包 (academic-paper-polisher.zip) 与沙盒文件 (cnki_academic_standard_2026.md)
        sk_up = c._client.post(
            f"/agent/{agent_id}/config/skills/upload",
            files={"file": ("academic-paper-polisher.zip", skill_zip_bytes, "application/zip")},
        )
        assert sk_up.status_code in (200, 201), f"Agent config skill upload failed: {sk_up.status_code} {sk_up.text}"
        print("AGENT SKILL MOUNTED:", sk_up.json()["skill"]["name"])

        f_up = c.upload_file("cnki_academic_standard_2026.md", std_file_bytes, mime_type="text/markdown")
        assert f_up.status_code in (200, 201), f_up.text
        std_file_id = f_up.json()["id"]

        fb_r = c._client.post(
            f"/agent/{agent_id}/config/files/batch",
            json={"upload_file_ids": [std_file_id]},
        )
        assert fb_r.status_code in (200, 201), f"Agent config file bind failed: {fb_r.status_code} {fb_r.text}"
        print("AGENT FILE MOUNTED:", [f["name"] for f in fb_r.json()["files"]])

        # 7. 发布原生 Agent + 开启后端服务 API + 生成 API Key
        pub_r = c._client.post(
            f"/agent/{agent_id}/publish",
            json={"version_note": "v1.0 完整挂载知网文献检索、查重、AI率检测、学术润色Skill与规范手册"},
        )
        assert pub_r.status_code == 200, f"Publish failed: {pub_r.status_code} {pub_r.text}"
        print("PUBLISHED AGENT:", pub_r.json()["result"])

        en_r = c._client.post(f"/agent/{agent_id}/api-enable", json={"enable_api": True})
        assert en_r.status_code == 200, en_r.text

        keys_r = c._client.get(f"/agent/{agent_id}/api-keys")
        existing_keys = keys_r.json().get("data", []) if keys_r.status_code == 200 else []
        if existing_keys:
            api_key = existing_keys[0]["token"]
        else:
            kr = c._client.post(f"/agent/{agent_id}/api-keys")
            assert kr.status_code in (200, 201), kr.text
            api_key = kr.json()["token"]

        print(f"RESULT_JSON={json.dumps({'agent_id': agent_id, 'api_key': api_key, 'dataset_id': dataset_id}, ensure_ascii=False)}")


if __name__ == "__main__":
    main()
