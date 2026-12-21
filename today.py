#!/usr/bin/env python3
"""今日消费速览（含折扣）。跨平台，依赖 hledger；用法见 justfile。"""
import json
import subprocess
import sys
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

JOURNAL = Path(__file__).with_name("hledger.journal")
RIGHT = 41  # 所有金额右对齐到该显示列（CJK 按 2 列计）


def dwidth(s):
    """终端显示宽度：东亚宽字符算 2 列，其余算 1 列。"""
    return sum(2 if unicodedata.east_asian_width(c) in ("W", "F") else 1 for c in s)


def amount_row(label, amount):
    """标签靠左、金额右对齐到 RIGHT 的一行。"""
    return label + " " * max(1, RIGHT - dwidth(label) - dwidth(amount)) + amount


def money(v):
    sign = "-" if v < 0 else ""
    return f"{sign}¥{abs(v):,.2f}"


def heading(period):
    """根据 hledger period 生成标题与副标题。"""
    t = date.today()
    if period == "today":
        return "今天", t.isoformat()
    if period == "this month":
        return "本月", t.strftime("%Y-%m")
    if ".." in period:
        a, b = period.split("..", 1)
        if b:
            try:
                end = (datetime.strptime(b, "%Y-%m-%d") - timedelta(days=1)).strftime("%Y-%m-%d")
            except ValueError:
                end = b
            return "区间", f"{a} ~ {end}"
        return "区间", f"{a} 起"
    return period, period


def amount_of(posting):
    amounts = posting.get("pamount") or []
    if not amounts:
        return 0.0
    q = amounts[0].get("aquantity") or {}
    return float(q.get("floatingPoint") or 0)


def main():
    when = next((a for a in sys.argv[1:] if not a.startswith("--")), "today")
    cmd = ["hledger", "-f", str(JOURNAL), "reg", "-p", when, "-O", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        print("hledger 调用失败：" + r.stderr.strip(), file=sys.stderr)
        sys.exit(1)

    records = json.loads(r.stdout) if r.stdout.strip() else []

    # reg -O json 每条记录只带一个 posting，按 ptransaction_ 归并成交易
    groups = {}
    for rec in records:
        if len(rec) < 4 or not isinstance(rec[3], dict):
            continue
        posting = rec[3]
        tid = posting.get("ptransaction_") or rec[0] or "?"
        g = groups.setdefault(tid, {"desc": "", "exp": 0.0, "disc": 0.0, "cat": ""})
        if rec[2]:
            g["desc"] = rec[2]
        acct = posting.get("paccount") or ""
        amt = amount_of(posting)
        if acct.startswith("expenses:"):
            g["exp"] += amt
            if not g["cat"]:
                parts = acct.split(":")
                g["cat"] = ":".join(parts[1:3]) if len(parts) >= 3 else parts[-1]
        elif acct.startswith("income:discount"):
            g["disc"] += amt

    items = [g for g in groups.values() if g["exp"] or g["disc"]]
    gross = sum(g["exp"] for g in items)
    discount = sum(g["disc"] for g in items)
    net = gross + discount

    label, sub = heading(when)
    print(f"[{label}消费] {sub} · {len(items)} 笔")
    print(amount_row("  原价", money(gross)))
    print(amount_row("  折扣", money(discount) if discount else "无"))
    print("  " + "-" * (RIGHT - 2))  # 虚线贯穿至金额列右缘
    print(amount_row("  实付", money(net)))

    if items:
        print()
        print("  消费种类：")
        by_cat = defaultdict(float)
        for g in items:
            by_cat[g["cat"] or "其他"] += g["exp"]
        for cat, amt in sorted(by_cat.items(), key=lambda x: -x[1]):
            print(amount_row("    " + cat, money(amt)))


if __name__ == "__main__":
    main()
