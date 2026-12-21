#!/usr/bin/env python3
"""消费分析：find / review。依赖 hledger，风格与 today.py 一致。"""
import json
import re
import subprocess
import sys
from collections import defaultdict
from datetime import date
from pathlib import Path

from today import amount_of, dwidth, money
from budget import CATS, read_budget, read_actual

HERE = Path(__file__).parent
JOURNAL = HERE / "hledger.journal"
LABEL_W = 20
COL_W = 13


def pad_left(s, w):
    return " " * max(0, w - dwidth(s)) + s


def pad_right(s, w):
    return s + " " * max(0, w - dwidth(s))


def get_records(period=None, extra_args=None):
    """取 reg JSON，返回 [(日期, 描述, 科目, 实付)]。
    同一交易的多条 posting 中，hledger 只在第一行写日期/描述，后续行为空——继承上一行。
    """
    cmd = ["hledger", "-f", str(JOURNAL), "reg"]
    if period:
        cmd += ["-p", period]
    if extra_args:
        cmd += extra_args
    cmd += ["-O", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        print("hledger 调用失败：" + r.stderr.strip(), file=sys.stderr)
        sys.exit(1)
    data = json.loads(r.stdout) if r.stdout.strip() else []
    rows = []
    last_date, last_desc = "", ""
    for rec in data:
        if len(rec) < 4 or not isinstance(rec[3], dict):
            continue
        p = rec[3]
        acct = p.get("paccount") or ""
        if not acct.startswith("expenses:"):
            continue
        if rec[0]:
            last_date, last_desc = rec[0], (rec[2] or "")
        rows.append((last_date, last_desc, acct, amount_of(p)))
    return rows


def raw_postings(period, query):
    """取指定查询的原始 posting [(日期, 描述, 科目, 金额)]，保留正负号。"""
    cmd = ["hledger", "-f", str(JOURNAL), "reg"]
    if period:
        cmd += ["-p", period]
    cmd += [query, "-O", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        print("hledger 调用失败：" + r.stderr.strip(), file=sys.stderr)
        sys.exit(1)
    data = json.loads(r.stdout) if r.stdout.strip() else []
    rows = []
    for rec in data:
        if len(rec) < 4 or not isinstance(rec[3], dict):
            continue
        p = rec[3]
        rows.append((rec[0], rec[2] if len(rec) > 2 and rec[2] else "",
                     p.get("paccount") or "", amount_of(p)))
    return rows


def command():
    return sys.argv[1] if len(sys.argv) > 1 else "find"


def first_arg(default=None):
    """命令名之后的第一个非 flag 参数。"""
    return next((a for a in sys.argv[2:] if not a.startswith("--")), default)


def cmd_find():
    """按关键词搜索描述/科目：最近优先，默认最多 30 笔，--all 看全部。"""
    kw = first_arg()
    if not kw:
        print("用法：just find <关键词> [--all]   例：just find 奶茶 / just find 机票 --all",
              file=sys.stderr)
        sys.exit(1)
    pat = re.compile(re.escape(kw), re.IGNORECASE)
    hits = [(d, desc, a, v) for d, desc, a, v in get_records()
            if pat.search(desc or "") or pat.search(a)]
    total = sum(v for *_, v in hits)
    print(f"[搜索] 「{kw}」命中 {len(hits)} 笔 · 合计 {money(total)}")
    if not hits:
        return
    hits.sort(key=lambda x: x[0], reverse=True)  # 最近在前
    show_all = "--all" in sys.argv[2:]
    limit = None if show_all else 30
    shown = hits if limit is None else hits[:limit]
    print("  " + "-" * 56)
    for d, desc, a, v in shown:
        short = a.replace("expenses:", "")
        print(f"  {d:<10}  {pad_left(money(v), 11)}  {pad_right(desc or '(无描述)', 20)} {short}")
    if limit is not None and len(hits) > limit:
        print(f"  ... 仅显示最近 {limit} 笔；加 --all 查看全部 {len(hits)} 笔")
    else:
        print("  " + "-" * 56)


def first_month():
    """账本中最早的消费月份（YYYY-MM），用于年度复盘的月数。"""
    rows = raw_postings("", "expenses")
    dates = sorted(r[0] for r in rows if r[0])
    return dates[0][:7] if dates else date.today().strftime("%Y-%m")


def cmd_review():
    """年度复盘：全年各预算项的执行情况，找出超支类别。"""
    year = first_arg(str(date.today().year))
    period = year
    first = first_month()
    start_m = int(first[5:7])
    cur = date.today()
    end_m = 12 if int(year) < cur.year else cur.month
    months = max(1, end_m - start_m + 1)
    note = "，本月未完结" if int(year) == cur.year else ""

    budget = read_budget(False)  # 2026 全年走旧预算
    budget.pop("family", None)
    actual = read_actual(period, False)

    print(f"[{year}年度复盘] {start_m:02d}-{end_m:02d}月（{months}个月{note}）· 旧预算口径")
    head = pad_right("  分类", LABEL_W) + "".join(
        pad_left(t, COL_W) for t in ("预算", "已花", "差额", "进度"))
    print(head)
    print("  " + "-" * (dwidth(head) - 2))

    rows = []
    for key, cn in CATS:
        if key == "family":
            continue
        b = budget.get(key, 0.0) * months
        a = actual.get(key, 0.0)
        if not b and not a:
            continue
        diff = b - a
        pct = (a / b * 100) if b else 0
        rows.append((cn, key, b, a, diff, pct))
    rows.sort(key=lambda x: x[4])  # 超支优先

    for cn, key, b, a, diff, pct in rows:
        flag = "!" if diff < 0 else " "
        cells = (
            pad_left(money(b), COL_W),
            pad_left(money(a), COL_W),
            pad_left((money(diff) if diff >= 0 else "-¥" + f"{abs(diff):,.2f}") + flag, COL_W),
            pad_left(f"{pct:.0f}%", COL_W),
        )
        print(pad_right("  " + cn, LABEL_W) + "".join(cells))

    print("  " + "-" * (dwidth(head) - 2))
    tb = sum(r[2] for r in rows if r[1] != "rent")
    ta = sum(r[3] for r in rows if r[1] != "rent")
    diff = tb - ta
    pct = (ta / tb * 100) if tb else 0
    cells = (
        pad_left(money(tb), COL_W), pad_left(money(ta), COL_W),
        pad_left((money(diff) if diff >= 0 else "-¥" + f"{abs(diff):,.2f}"), COL_W),
        pad_left(f"{pct:.0f}%", COL_W),
    )
    print(pad_right("  房租外合计", LABEL_W) + "".join(cells))
    print("  注：预算=月预算×月数；! 为超支；差额=预算−已花")


def cmd_reimburse():
    """待报销：带 :business: 且未打 :reimbursed: 的垫付交易。报销后给那笔垫付加 :reimbursed: 即可。"""
    cmd = ["hledger", "-f", str(JOURNAL), "reg",
           "tag:business", "not:tag:reimbursed", "-O", "json"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        print("hledger 查询失败：" + r.stderr.strip(), file=sys.stderr)
        sys.exit(1)
    data = json.loads(r.stdout) if r.stdout.strip() else []
    rows = []
    last_date, last_desc = "", ""
    for rec in data:
        if len(rec) < 4 or not isinstance(rec[3], dict):
            continue
        acct = rec[3].get("paccount") or ""
        if not acct.startswith("expenses:"):
            continue
        if rec[0]:
            last_date, last_desc = rec[0], (rec[2] or "")
        rows.append((last_date, last_desc, acct, amount_of(rec[3])))

    total = sum(v for _, _, _, v in rows)
    print(f"[待报销] 未冲回 {len(rows)} 笔 · 合计 {money(total)}")
    print("  " + "-" * 56)
    if not rows:
        print("  无待报销")
        return
    for d, desc, acct, v in sorted(rows, key=lambda x: x[0], reverse=True):
        short = acct.replace("expenses:", "")
        print(f"  {d:<10}  {pad_left(money(v), 11)}  {pad_right(desc[:18], 20)} {short}")
    print("  " + "-" * 56)
    print("  报销到账后：给该笔垫付交易加 ; :reimbursed: 标签，即从清单移除")


def main():
    cmd = command()
    if cmd == "find":
        cmd_find()
    elif cmd == "review":
        cmd_review()
    elif cmd == "reimburse":
        cmd_reimburse()
    else:
        print(f"未知命令：{cmd}。可用：find / review / reimburse", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
