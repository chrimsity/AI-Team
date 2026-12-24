"""密封圈/密封槽本体校验演示。只报警，不改数。规则仅为示例，不是工程标准。"""
import json
import re
import sys
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

# 演示规则，实际使用前须换成工程师批准的规则
SQUEEZE_RANGE = (0.15, 0.25)
MIN_READS = 2
FIELDS = {"section_mm": "线径", "depth_mm": "槽深"}


@dataclass(frozen=True)
class Reading:
    """一次解析得到的一个字段，连同图上证据。"""
    value: object
    unit: str
    raw_text: str
    page: int


def check_field(name, reads):
    issues = []
    if len(reads) < MIN_READS:
        issues.append(f"{name}：独立读取少于 {MIN_READS} 次")
    for r in reads:
        v = r.value
        if (isinstance(v, bool) or not isinstance(v, (int, float))
                or not isfinite(v) or v <= 0):
            issues.append(f"{name}：缺失或非法尺寸")
            continue
        if r.unit != "mm":
            issues.append(f"{name}：单位不是 mm（{r.unit!r}）")
        found = re.search(r"\d+(?:\.\d+)?", r.raw_text)
        if not found or abs(float(found.group()) - v) > 1e-9:
            issues.append(f"{name}：解析值 {v} 与原始文字 {r.raw_text!r} 不符")
    if len({(str(r.value), r.unit) for r in reads}) > 1:
        issues.append(f"{name}：多次读取结果不一致 {[r.value for r in reads]}")
    return issues


def validate(case):
    """返回 (状态, 问题列表)。不修改输入。"""
    issues = []
    rel = case["relation"]
    if rel["seal_id"] != case["seal_id"] or rel["groove_id"] != case["groove_id"]:
        issues.append("装配关系不匹配")
    if rel.get("source") not in ("装配图", "BOM", "工程师确认"):
        issues.append("装配关系缺少可信出处")

    values = {}
    for key, name in FIELDS.items():
        reads = [Reading(**r) for r in case[key]]
        found = check_field(name, reads)
        issues += found
        if not found:
            values[key] = reads[0].value

    if len(values) == len(FIELDS):
        squeeze = (values["section_mm"] - values["depth_mm"]) / values["section_mm"]
        low, high = SQUEEZE_RANGE
        if not low - 1e-9 <= squeeze <= high + 1e-9:
            issues.append(f"压缩率 {squeeze:.1%} 超出演示规则")
    issues = list(dict.fromkeys(issues))
    return ("REVIEW" if issues else "PASS_DEMO"), issues


def main(folder):
    for path in sorted(Path(folder).glob("*.json")):
        case = json.loads(path.read_text(encoding="utf-8"))
        status, issues = validate(case)
        print(f"{case['title']}: {status} {'；'.join(issues)}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).parent / "cases")
