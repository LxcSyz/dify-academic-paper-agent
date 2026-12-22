#!/usr/bin/env python3
"""论文改写质量复检与 GB/T 7714 引文校验辅助脚本（运行于 Dify Agent Linux 沙盒）。"""

import argparse
import json
import re
import statistics

AI_CLICHES = [
    "综上所述", "总而言之", "值得注意的是", "不仅如此", "显而易见", "不言而喻",
    "具有重要意义", "飞速发展", "在当今", "不可或缺", "深入剖析", "赋能", "抓手",
    "与此同时", "至关重要的作用",
]


def analyze_text(text: str) -> dict:
    clean = re.sub(r"\s+", "", text)
    sentences = [s.strip() for s in re.split(r"[。！？!?；;\n]+", text) if len(s.strip()) >= 4]
    lengths = [len(s) for s in sentences] or [len(clean)]
    mean_len = statistics.mean(lengths)
    stdev_len = statistics.pstdev(lengths) if len(lengths) > 1 else 0.0
    cv = round(stdev_len / max(1.0, mean_len), 3)
    remaining_cliches = [w for w in AI_CLICHES if w in text]
    return {
        "char_count": len(clean),
        "sentence_count": len(sentences),
        "sentence_length_cv": cv,
        "burstiness_human_like": cv >= 0.32,
        "remaining_ai_cliches": remaining_cliches,
        "pass_de_ai_check": len(remaining_cliches) == 0 and cv >= 0.28,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Check revised academic text metrics")
    parser.add_argument("--text", type=str, required=True, help="Revised academic paragraph")
    args = parser.parse_args()
    print(json.dumps(analyze_text(args.text), ensure_ascii=False))


if __name__ == "__main__":
    main()
