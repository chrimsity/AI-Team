"""独立核算演练的渠道变化。只读同目录的模拟数据，使用 Python 3 标准库。"""
import csv
from pathlib import Path


def verify(path):
    rows = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        data = csv.DictReader(stream)
        if data.fieldnames != ["channel", "previous", "current"]:
            raise ValueError("演练字段不符")
        for item in data:
            key = item["channel"].strip()
            if not key or key in rows or None in item:
                raise ValueError("渠道缺失、重复或存在多余字段")
            before, after = int(item["previous"]), int(item["current"])
            if before <= 0 or after < 0:
                raise ValueError("演练要求上期为正，本期非负")
            rows[key] = before, after
    if set(rows) != {"线上商城", "线下门店", "合作分销"}:
        raise ValueError("渠道清单与演练不符")
    total, current = map(sum, zip(*rows.values()))
    if (total, current) != (100000, 70000):
        raise ValueError("未通过财务总额核对")
    change = current - total
    print(f"上期 {total:,} 元，本期 {current:,} 元，变化 {change:+,} 元（{change/total:+.2%}）")
    for name, (before, after) in rows.items():
        delta = after - before
        print(f"{name}  {delta:+,} 元  变化率 {delta/before:+.2%}  对净减少额的贡献 {delta/change:.2%}")
    print("以上仅核算金额和比例。渠道汇总不能证明销售变化的原因。")


if __name__ == "__main__":
    verify(Path(__file__).with_name("sales.csv"))
