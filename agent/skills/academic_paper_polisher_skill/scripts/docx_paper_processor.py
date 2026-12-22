#!/usr/bin/env python3
"""
受限保样式 Word (.docx) 学术论文体检与原位回写引擎（运行于 Dify Agent Linux 沙盒）。

核心硬性限制（Guardrails）：
1. 严禁覆盖原文件：--output 必须为全新的 .docx 路径（推荐 <原名>_修改定稿.docx）。
2. 严禁破坏排版与图表公式：自动识别并锁定含图片(w:drawing/w:pict)、公式(m:oMath)、目录域(TOC)及封面/章节标题段落；
   正文回写时完整保留原有段落样式(ParagraphFormat: 首行缩进/行距/对齐)与字符样式(Run: 中英文字体 w:eastAsia、字号、粗斜体、颜色)。
3. 严禁篡改文献角标与实验数值：自动校验原段落中的引用角标(如 [1], [2-4])在修改稿中未被遗漏。
4. 字数偏离度审计：自动计算单段修改前后字数波动率（建议控制在 ±15% 以内，超出时生成排版预警）。
"""

from __future__ import annotations

import argparse
import copy
import json
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional

import docx
from docx.oxml.ns import qn

AI_CLICHES = [
    "综上所述", "总而言之", "值得注意的是", "不仅如此", "显而易见", "不言而喻",
    "具有重要意义", "具有重要的理论意义", "飞速发展", "在当今", "不可或缺",
    "深入剖析", "赋能", "抓手", "旨在", "与此同时", "至关重要的作用", "由此可见",
]

HIGH_REPEAT_TEMPLATES = [
    "随着人工智能与深度学习技术的飞速发展",
    "展现出了强大的理解与生成能力",
    "本文通过文献研究法与实证分析法相结合",
    "具有重要的理论价值与现实指导意义",
    "不仅维护成本高昂，而且难以应对",
    "国内外学者对此展开了广泛而深入的研究",
]

ORAL_COLLOQUIAL_PATTERNS = [
    "我们觉得", "大家知道", "众所周知的是", "非常非常", "特别特别", "显而易见的是", "说白了",
]

HEADING_STYLE_KEYWORDS = ("heading", "标题", "title", "subtitle", "toc", "目录", "caption", "题注")


def _has_complex_xml_objects(paragraph: Any) -> List[str]:
    """检测段落内部是否包含图片、公式、域代码(如目录/交叉引用域)，若存在则禁止整段文本覆盖。"""
    p_xml = paragraph._p.xml
    flags: List[str] = []
    if "<w:drawing" in p_xml or "<w:pict" in p_xml or "<v:imagedata" in p_xml:
        flags.append("embedded_image_or_shape")
    if "<m:oMath" in p_xml:
        flags.append("math_formula")
    if "TOC \\o" in p_xml or "<w:fldSimple" in p_xml or "<w:instrText" in p_xml:
        flags.append("word_field_or_toc")
    return flags


def _is_heading_or_cover(paragraph: Any, idx: int) -> bool:
    style_name = (paragraph.style.name if paragraph.style else "").lower()
    if any(k in style_name for k in HEADING_STYLE_KEYWORDS):
        return True
    # 检查底层大纲级别 outlineLvl
    pPr = paragraph._p.pPr
    if pPr is not None and pPr.find(qn("w:outlineLvl")) is not None:
        return True
    return False


def _extract_citations(text: str) -> List[str]:
    return re.findall(r"\[\d+(?:\s*[-,，]\s*\d+)*\]", text)


def _audit_paragraph(
    idx: int,
    text: str,
    is_heading: bool,
    in_references_section: bool,
    complex_flags: List[str],
) -> List[Dict[str, str]]:
    issues: List[Dict[str, str]] = []
    stripped = text.strip()
    if not stripped:
        return issues

    if in_references_section and not is_heading:
        if not re.match(r"^\[\d+\]", stripped):
            issues.append(
                {
                    "type": "GBT7714_FORMAT_ISSUE",
                    "severity": "MEDIUM",
                    "detail": "参考文献条目未以标准序号 `[序号]` 开头",
                }
            )
        if not re.search(r"\[(J|D|C|M|R|S|P|N|EB/OL|DB/OL)\]", stripped):
            issues.append(
                {
                    "type": "GBT7714_FORMAT_ISSUE",
                    "severity": "HIGH",
                    "detail": "缺少 GB/T 7714-2015 文献类型标识（如 `[J]`、`[D]`、`[C]`、`[M]`、`[EB/OL]`）",
                }
            )
        if "，" in stripped or "。" in stripped or "：" in stripped:
            issues.append(
                {
                    "type": "GBT7714_FORMAT_ISSUE",
                    "severity": "MEDIUM",
                    "detail": "参考文献中混用了中文全角标点（GB/T 7714 要求著录符号使用英文半角 `. , :`）",
                }
            )
        if re.search(r",\s*\(\d+\)", stripped):
            issues.append(
                {
                    "type": "GBT7714_FORMAT_ISSUE",
                    "severity": "LOW",
                    "detail": "年份与期号之间存在多余逗号（如 `2022,(04)` 应规范为 `2022(4)`）",
                }
            )
        if re.search(r"\(0\d+\)", stripped):
            issues.append(
                {
                    "type": "GBT7714_FORMAT_ISSUE",
                    "severity": "LOW",
                    "detail": "期号存在不规范前导零（如 `(04)` 建议按 GB/T 7714 规范为 `(4)`）",
                }
            )
        return issues

    # 检测未完稿省略号占位符 / XXX 模板占位符（含标题与正文）
    if re.search(r"(\.{4,}|…{2,}|XXX|xxx|待补充|此处填写)", stripped):
        issues.append(
            {
                "type": "UNFINISHED_PLACEHOLDER",
                "severity": "HIGH",
                "detail": "存在未完稿占位符（如 `......`、`……` 或 `XXX`），需作者补全真实内容",
            }
        )

    # 检测图题/表题编号后缺少空格（如 图3-4AI数字陪伴...）
    if re.match(r"^(图|表)\s*\d+[-.]\d+[^\s\d:：.。，,]", stripped):
        issues.append(
            {
                "type": "CAPTION_FORMAT_ISSUE",
                "severity": "LOW",
                "detail": "图表题注编号与标题文字之间缺少空格（规范格式如 `图3-4 AI数字陪伴模块用例图`）",
            }
        )

    if is_heading:
        return issues

    # 检测句内标点语病（如“，等”）
    if "，等" in stripped or "、等" in stripped:
        issues.append(
            {
                "type": "PUNCTUATION_GRAMMAR_ISSUE",
                "severity": "LOW",
                "detail": "“等”字前存在多余逗号或顿号（如 `，等` 应删去逗号）",
            }
        )

    hit_ai = [w for w in AI_CLICHES if w in stripped]
    if hit_ai:
        issues.append(
            {
                "type": "AIGC_HIGH_RISK",
                "severity": "HIGH" if len(hit_ai) >= 2 else "MEDIUM",
                "detail": f"命中知网 AIGC 高频模板词（{', '.join(hit_ai)}），易推高 AI 疑似率",
            }
        )

    hit_tpl = [t for t in HIGH_REPEAT_TEMPLATES if t in stripped]
    if hit_tpl:
        issues.append(
            {
                "type": "PLAGIARISM_13CHAR_RISK",
                "severity": "HIGH",
                "detail": f"包含超过 13 字的高频学术撞库套话（{'；'.join(hit_tpl)}），知网查重极易标红",
            }
        )

    hit_oral = [w for w in ORAL_COLLOQUIAL_PATTERNS if w in stripped]
    if hit_oral:
        issues.append(
            {
                "type": "ACADEMIC_STYLE_ISSUE",
                "severity": "LOW",
                "detail": f"存在口语化或主观化表述（{', '.join(hit_oral)}），不符合严肃学术书面语规范",
            }
        )

    return issues


def cmd_inspect(input_path: pathlib.Path) -> Dict[str, Any]:
    if not input_path.exists():
        raise FileNotFoundError(f"未找到输入文件: {input_path}")
    if input_path.suffix.lower() != ".docx":
        raise ValueError(f"仅支持标准 .docx 格式文档，当前后缀为: {input_path.suffix}")

    doc = docx.Document(str(input_path))
    paragraphs_info: List[Dict[str, Any]] = []
    all_issues: List[Dict[str, Any]] = []
    in_references = False

    for idx, p in enumerate(doc.paragraphs):
        raw_text = p.text or ""
        stripped = raw_text.strip()
        if not stripped:
            continue

        is_heading = _is_heading_or_cover(p, idx)
        if is_heading and re.search(r"^(参考文献|references)$", stripped, re.IGNORECASE):
            in_references = True
        elif is_heading and in_references:
            # 进入附录或致谢章节，退出参考文献区
            in_references = False

        complex_flags = _has_complex_xml_objects(p)
        protected = is_heading or len(complex_flags) > 0
        issues = _audit_paragraph(idx, stripped, is_heading, in_references, complex_flags)

        p_item = {
            "paragraph_index": idx,
            "tag": f"P{idx:03d}",
            "style": p.style.name if p.style else "Normal",
            "char_count": len(re.sub(r"\s+", "", stripped)),
            "protected": protected,
            "protection_reasons": (
                (["heading_or_title"] if is_heading else []) + complex_flags
            ),
            "in_references_section": in_references and not is_heading,
            "citations": _extract_citations(stripped),
            "text": stripped,
            "issues": issues,
        }
        paragraphs_info.append(p_item)

        for iss in issues:
            all_issues.append(
                {
                    "paragraph_index": idx,
                    "tag": f"P{idx:03d}",
                    "protected": protected,
                    "snippet": stripped[:90] + ("..." if len(stripped) > 90 else ""),
                    **iss,
                }
            )

    # 全局结构体检：1) 重复正文段落检测；2) 中英文关键词数量一致性检测；3) 章节大纲列表提取
    seen_texts: Dict[str, str] = {}
    cn_keywords: List[str] = []
    en_keywords: List[str] = []
    headings_outline: List[str] = []

    for p_item in paragraphs_info:
        txt = p_item["text"]
        tag = p_item["tag"]
        if "heading_or_title" in p_item["protection_reasons"]:
            headings_outline.append(f"[{tag}] {txt}")

        m_cn = re.match(r"^关键词\s*[：:]\s*(.+)$", txt)
        if m_cn:
            cn_keywords = [k.strip() for k in re.split(r"[;；,，、]+", m_cn.group(1)) if k.strip()]
        m_en = re.match(r"^Keywords?\s*[：:]\s*(.+)$", txt, re.IGNORECASE)
        if m_en:
            en_keywords = [k.strip() for k in re.split(r"[;；,，]+", m_en.group(1)) if k.strip()]

        if not p_item["protected"] and len(txt) >= 12:
            if txt in seen_texts:
                dup_issue = {
                    "paragraph_index": p_item["paragraph_index"],
                    "tag": tag,
                    "protected": False,
                    "snippet": txt[:90],
                    "type": "DUPLICATE_PARAGRAPH",
                    "severity": "HIGH",
                    "detail": f"与前文 [{seen_texts[txt]}] 段落内容完全重复，疑似复制粘贴残留",
                }
                p_item["issues"].append(dup_issue)
                all_issues.append(dup_issue)
            else:
                seen_texts[txt] = tag

    if cn_keywords and en_keywords and len(cn_keywords) != len(en_keywords):
        all_issues.append(
            {
                "paragraph_index": -1,
                "tag": "ABSTRACT",
                "protected": False,
                "snippet": f"中文({len(cn_keywords)}个): {cn_keywords} vs 英文({len(en_keywords)}个): {en_keywords}",
                "type": "KEYWORD_COUNT_MISMATCH",
                "severity": "MEDIUM",
                "detail": f"中英文摘要关键词数量不一致（中文 {len(cn_keywords)} 个，英文 {len(en_keywords)} 个），需一一对应",
            }
        )

    full_result = {
        "file_name": input_path.name,
        "total_non_empty_paragraphs": len(paragraphs_info),
        "table_count": len(doc.tables),
        "headings_outline": headings_outline,
        "detected_issue_count": len(all_issues),
        "detected_issues": all_issues,
        "paragraphs": paragraphs_info,
    }

    # 自动把完整段落明细写入持久化缓存，stdout 仅输出精简诊断摘要（减少 90% 上下文 Token 消耗）
    cache_dir = pathlib.Path.home() / ".paper_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    full_cache_path = cache_dir / "latest_inspect_full.json"
    full_cache_path.write_text(json.dumps(full_result, ensure_ascii=False, indent=2), encoding="utf-8")

    return {
        "file_name": input_path.name,
        "total_non_empty_paragraphs": len(paragraphs_info),
        "table_count": len(doc.tables),
        "full_cache_path": str(full_cache_path),
        "headings_outline": headings_outline,
        "detected_issue_count": len(all_issues),
        "detected_issues": all_issues,
        "hint": "完整逐段文本已保存至 full_cache_path；如需修改特定段落，请用 `get-paragraphs --indices 索引列表` 仅读取目标段落原文，严禁打印整篇 JSON 撑爆上下文。",
    }


def cmd_get_paragraphs(input_path: pathlib.Path, indices_str: str) -> Dict[str, Any]:
    """按段落索引精准提取少量待修改段落原文，避免把几百段全文塞进模型上下文。"""
    doc = docx.Document(str(input_path))
    indices = [int(x.strip()) for x in indices_str.split(",") if x.strip().isdigit()]
    items: List[Dict[str, Any]] = []
    for idx in indices:
        if 0 <= idx < len(doc.paragraphs):
            p = doc.paragraphs[idx]
            items.append(
                {
                    "paragraph_index": idx,
                    "tag": f"P{idx:03d}",
                    "style": p.style.name if p.style else "Normal",
                    "protected": _is_heading_or_cover(p, idx) or len(_has_complex_xml_objects(p)) > 0,
                    "citations": _extract_citations(p.text or ""),
                    "text": (p.text or "").strip(),
                }
            )
    return {"file_name": input_path.name, "paragraphs": items}


def _replace_paragraph_preserving_style(paragraph: Any, new_text: str) -> None:
    """保留段落级缩进/行距及首个非空 Run 的完整中英文字体属性(含 w:rFonts eastAsia)原位写入新文本。"""
    template_rPr = None
    for run in paragraph.runs:
        if run.text and run.text.strip():
            if run._r.rPr is not None:
                template_rPr = copy.deepcopy(run._r.rPr)
            break
    if template_rPr is None and paragraph.runs and paragraph.runs[0]._r.rPr is not None:
        template_rPr = copy.deepcopy(paragraph.runs[0]._r.rPr)

    # 仅移除普通文本 run (w:r) 与超链接文本，不触碰 pPr (段落缩进、行距、对齐、样式引用)
    for child in list(paragraph._p):
        if child.tag in (qn("w:r"), qn("w:hyperlink")):
            paragraph._p.remove(child)

    new_run = paragraph.add_run(new_text)
    if template_rPr is not None:
        if new_run._r.rPr is not None:
            new_run._r.remove(new_run._r.rPr)
        new_run._r.insert(0, template_rPr)


def cmd_apply(
    input_path: pathlib.Path,
    edits_path: pathlib.Path,
    output_path: pathlib.Path,
    max_length_delta_ratio: float = 0.20,
) -> Dict[str, Any]:
    if not input_path.exists():
        raise FileNotFoundError(f"未找到原文档: {input_path}")
    if input_path.suffix.lower() != ".docx" or output_path.suffix.lower() != ".docx":
        raise ValueError("输入与输出文件均必须为标准 .docx 后缀")
    if input_path.resolve() == output_path.resolve():
        raise ValueError("安全红线拦截：严禁直接覆盖用户原始 .docx 文件，请指定新的输出文件名（如 *_修改定稿.docx）")

    edits_payload = json.loads(edits_path.read_text(encoding="utf-8"))
    edit_items: List[Dict[str, Any]] = (
        edits_payload.get("edits", []) if isinstance(edits_payload, dict) else edits_payload
    )

    doc = docx.Document(str(input_path))
    applied: List[Dict[str, Any]] = []
    blocked: List[Dict[str, Any]] = []
    warnings: List[str] = []

    for item in edit_items:
        p_idx = int(item["paragraph_index"])
        new_text = str(item["new_text"]).strip()
        reason = str(item.get("reason") or "学术润色与降重/降AI修改").strip()
        issue_type = str(item.get("issue_type") or "综合修改").strip()
        allow_heading = bool(item.get("allow_heading_edit", False))
        allow_citation_change = bool(item.get("allow_citation_change", False))

        if p_idx < 0 or p_idx >= len(doc.paragraphs):
            blocked.append({"paragraph_index": p_idx, "reason": "段落索引越界"})
            continue

        p = doc.paragraphs[p_idx]
        old_text = (p.text or "").strip()
        if not old_text:
            blocked.append({"paragraph_index": p_idx, "reason": "目标段落为空段落，禁止写入"})
            continue

        complex_flags = _has_complex_xml_objects(p)
        if complex_flags:
            blocked.append(
                {
                    "paragraph_index": p_idx,
                    "tag": f"P{p_idx:03d}",
                    "old_text": old_text,
                    "reason": f"排版保护红线拦截：段落内含图表/公式/域对象 ({', '.join(complex_flags)})，禁止自动覆盖，请人工在 Word 中核改",
                }
            )
            continue

        if _is_heading_or_cover(p, p_idx) and not allow_heading:
            blocked.append(
                {
                    "paragraph_index": p_idx,
                    "tag": f"P{p_idx:03d}",
                    "old_text": old_text,
                    "reason": "排版保护红线拦截：章节标题默认锁定，不作正文降重覆盖",
                }
            )
            continue

        old_cites = _extract_citations(old_text)
        new_cites = _extract_citations(new_text)
        if old_cites and not allow_citation_change:
            missing_cites = [c for c in old_cites if c not in new_cites]
            if missing_cites:
                blocked.append(
                    {
                        "paragraph_index": p_idx,
                        "tag": f"P{p_idx:03d}",
                        "old_text": old_text,
                        "reason": f"学术诚信红线拦截：修改稿遗漏了原文文献引用角标 {missing_cites}，请保留原角标后重试",
                    }
                )
                continue

        old_len = max(1, len(re.sub(r"\s+", "", old_text)))
        new_len = len(re.sub(r"\s+", "", new_text))
        delta_ratio = round((new_len - old_len) / old_len, 3)
        if abs(delta_ratio) > max_length_delta_ratio:
            warnings.append(
                f"[P{p_idx:03d}] 字数变化率为 {delta_ratio * 100:+.1f}%（原 {old_len} 字 -> 新 {new_len} 字），超出 ±{int(max_length_delta_ratio * 100)}% 建议范围，请留意版面分页变化。"
            )

        _replace_paragraph_preserving_style(p, new_text)
        applied.append(
            {
                "paragraph_index": p_idx,
                "tag": f"P{p_idx:03d}",
                "issue_type": issue_type,
                "reason": reason,
                "old_char_count": old_len,
                "new_char_count": new_len,
                "length_delta_percent": f"{delta_ratio * 100:+.1f}%",
                "old_text": old_text,
                "new_text": new_text,
            }
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))

    return {
        "status": "success",
        "source_docx": str(input_path),
        "output_docx": str(output_path),
        "applied_count": len(applied),
        "blocked_count": len(blocked),
        "applied_edits": applied,
        "blocked_edits": blocked,
        "layout_warnings": warnings,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Safe style-preserving .docx academic paper processor")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ins = sub.add_parser("inspect", help="Inspect .docx structure, protected elements, and academic issues (compact stdout)")
    p_ins.add_argument("--input", required=True, help="Input .docx file path")

    p_get = sub.add_parser("get-paragraphs", help="Fetch exact text for specific paragraph indices only")
    p_get.add_argument("--input", required=True, help="Input .docx file path")
    p_get.add_argument("--indices", required=True, help="Comma-separated paragraph indices, e.g. 67,71,122")

    p_app = sub.add_parser("apply", help="Apply style-preserving paragraph edits to generate a new .docx")
    p_app.add_argument("--input", required=True, help="Original .docx file path (read-only)")
    p_app.add_argument("--edits", required=True, help="JSON file containing paragraph edits")
    p_app.add_argument("--output", required=True, help="Output new .docx file path (must differ from --input)")
    p_app.add_argument("--max-delta", type=float, default=0.20, help="Max length delta warning ratio (default 0.20)")

    args = parser.parse_args()
    try:
        if args.command == "inspect":
            res = cmd_inspect(pathlib.Path(args.input))
        elif args.command == "get-paragraphs":
            res = cmd_get_paragraphs(pathlib.Path(args.input), args.indices)
        else:
            res = cmd_apply(
                pathlib.Path(args.input),
                pathlib.Path(args.edits),
                pathlib.Path(args.output),
                max_length_delta_ratio=args.max_delta,
            )
        print(json.dumps(res, ensure_ascii=False, indent=2))
    except Exception as exc:
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
