#!/usr/bin/env python3
"""放宽后的排除项判据验收（2026-12-14）。`archetypes._soft` 只许放宽结构成分。

四关，全过才算放宽是安全的：
  1. 自匹配    —— 每条短语的软正则必须匹配它自己（放宽不能把真值判成错）
  2. 不串台    —— 三条软正则里任何一条都**不得**匹配同场景那个「不排除」的项
  3. forbid 不误伤 —— 软化后的 forbid 不得匹配 e1+e2+e3 拼起来的正确答案
  4. 缩写能过  —— 中文常见缩写（去「的」、去「来自」、去方位词、去中心语）和近义功能语素必须判对

  python3 check_soft.py
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import archetypes as A    # noqa: E402
import scenarios as SC    # noqa: E402

ABBR = [(r"的", ""), (r"^来自", ""), (r"^位于", ""), (r"^属于", ""), (r"下的", ""), (r"中的", ""),
        (r"没有", "无"), (r"不含", "无"), (r"全部", "所有")]


def main():
    bad = []
    n = 0
    for sid, seed in sorted(SC.ALL.items()):
        sl = seed["use"]["excluded"]["slots"]
        e = [sl["e1"], sl["e2"], sl["e3"]]
        keep = sl["keep"]
        pats = [A._soft(x) for x in e]
        kpat = A._soft(keep)
        for x, p in zip(e, pats):
            n += 1
            if not re.search(p, x):
                bad.append("%s 自匹配失败: %r 不匹配 %r" % (sid, p, x))
            if re.search(p, keep):
                bad.append("%s 串台: %r 匹配了不排除项 %r" % (sid, p, keep))
            for a, b in ABBR:
                y = re.sub(a, b, x)
                if y != x and not re.search(p, y):
                    bad.append("%s 缩写判错: %r 不匹配缩写 %r（原 %r）" % (sid, p, y, x))
        if re.search(kpat, "、".join(e)):
            bad.append("%s forbid 误伤: %r 匹配了正确答案 %r" % (sid, kpat, "、".join(e)))
        if not re.search(kpat, keep):
            bad.append("%s forbid 自匹配失败: %r 不匹配 %r" % (sid, kpat, keep))
    print("排除项软判据验收：%d 个场景 × 3 条短语 = %d 条" % (len(SC.ALL), n))
    if bad:
        print("不通过：")
        for b in bad:
            print("  " + b)
        return 1
    print("四关全过（自匹配 / 不串台 / forbid 不误伤 / 缩写能过）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
