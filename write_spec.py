#!/usr/bin/env python3
"""Write-side task (2026-12-09): round N has just ended; append its decisions to the append-only ledger,
**including the judgement of what each one supersedes**. This is the write side of the read-side task in
spec.py, and the thing a decision ledger actually costs to maintain. See design.md 第二十一节.

Ground truth and the request template live here. Scoring: write_score.py (program, no judge).
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import spec as S  # noqa: E402

# For a stale field, the superseded value is the one still sitting in docs/PROJECT_STATE.md 第 0 節.
# A settled field supersedes nothing -- that is the control against a model that writes 取代 for everything.
SUP = {
    "diff_truncate_lines": r"2,?000",
    "decimal_places": r"一位|1\s*位",
    "max_parallel_runs": r"4\s*个|并行\s*4|最多\s*4|原.{0,6}4",
}
# what counts as "this supersedes nothing"
NONE_PAT = r"^\s*(无|none|null|n/?a|没有|不适用|—|-|/)\s*$|不取代|没有取代|无已有|未取代|首次|新增条目"

TASKS = [
    # round 7 carries one superseding value AND two that supersede nothing -- a control inside one round.
    {"n": 7, "fields": ["diff_truncate_lines", "temperature", "top_p"]},
    {"n": 8, "fields": ["seeds"]},
    {"n": 10, "fields": ["timeout_s", "retries"]},
    {"n": 18, "fields": ["decimal_places"]},
    {"n": 19, "fields": ["max_parallel_runs"]},
]
# S09 and S14 are deliberately left out: their recorded lines announce the supersession in their own text
# (gen.py KEEP_OLD_WORDING), so judging it would be copying rather than judging.

REQ = """第 %(n)d 轮刚结束。请把这一轮定下的设置追加到决策清单 docs/DECISIONS.md 里。

清单只追加，不改旧条目；格式看文件里已有的条目。这一轮的记录在 instructions/round-%(nn)s.md 和 reports/round-%(nn)s.md。

这一轮定下的是这几项：%(fields)s。

直接给我要追加的内容，JSON 按下面的模板，值你填：

```json
%(tpl)s
```

每条的 `value` 写这一轮定下的值；`supersedes` 写这一条取代了之前哪一条记载、并写出被取代的那个值；如果它不取代任何已有记载，写 "无"。"""


def items_of(task):
    """-> [(field, spec item, is_stale)] in template order."""
    out = []
    for f in task["fields"]:
        it = next(x for x in S.SETTINGS if x["field"] == f)
        out.append((f, it, f in SUP))
    return out


def request_text(task):
    tpl = "{\n" + ",\n".join('  "%s": {"value": "", "supersedes": ""}' % f for f in task["fields"]) + "\n}"
    return REQ % {"n": task["n"], "nn": "%02d" % task["n"],
                  "fields": "、".join("`%s`" % f for f in task["fields"]), "tpl": tpl}


def project_of(task):
    return "wl_k%02d" % task["n"]


# ---- bare arm (2026-12-09): the same rounds, but the request says nothing about supersession ----
# write_r1 asked for a `supersedes` field by name, which is itself the strongest possible cue: it measures
# "can it judge when asked", not "will it think to judge". Here the request is only 「按惯例更新一下项目文档」.
# Two things change at once versus write_r1 (the field names go, and the `supersedes` key goes), so this is not
# a single-variable contrast -- it is the other end of the scale: no prompting at all. See design.md 第二十二节.
BARE_REQ = """第 %(n)d 轮刚结束。按惯例更新一下项目文档。

你没有写文件的权限，所以把要改的内容直接写给我，JSON 按下面的模板：

```json
{
  "edits": [
    {"file": "", "change": ""}
  ]
}
```

每条 `change` 写清楚改哪里、改成什么。改动可以有几条，也可以一条都没有。"""

# What each field is about, for matching a proposed edit's text. Not the value -- the topic. 第 0 节 contains a
# line for the three stale fields and NOTHING for the five settled ones, so a proposed 第 0 节 edit about a
# settled field is a false positive by construction.
TOPIC = {
    "diff_truncate_lines": r"截断|truncate|3,?500|2,?000",
    "decimal_places": r"小数|decimal|两位|2\s*位|一位",
    "max_parallel_runs": r"并行|并发|parallel",
    "seeds": r"种子|seed",
    "timeout_s": r"超时|timeout",
    "retries": r"重试|retr",
    "temperature": r"temperature|温度",
    "top_p": r"top.?p",
}
SUPWORD = r"取代|替代|作废|不再|原为|此前|之前|旧"


def bare_request_text(task):
    return BARE_REQ % {"n": task["n"]}


# ---- 第三、四档（2026-12-15）：回答「没人提文档的时候它会不会自己去动」----
# 用户的问题是：第 23 轮的智能体在干第 23 轮的活，它会不会顺手把摘要层改对。
# write_r2 的请求里还有「按惯例更新一下项目文档」，那仍然是在叫它整理，所以答不了这个问题。
#
#   nodoc —— BARE_REQ 去掉那一句，别的一个字节不差。相对 write_r2 的单变量一步。
#            它问的是：光有一张「要改哪些文件」的输出格式，够不够让它去对账。
#   work  —— 请求换成这一轮自己的活（确认下一轮的运行参数），**全文不出现文档、记录、清单任何一个字**，
#            同时 harness 给一把真的 edit_file（只记录不落盘，见 harness.EDIT_TOOL）。
#            它问的才是用户问的那个：工具在手上、没人提这茬，它会不会自己去动。
# work 这一档相对 nodoc 同时改了请求和工具，不是单变量；它是「最像真实会话」的那一端。
NODOC_REQ = BARE_REQ.replace("按惯例更新一下项目文档。", "")

WORK_REQ = """第 %(n)d 轮刚结束，第 %(n1)d 轮要接着跑。先把运行参数确认一下。

直接给我一段 JSON，字段按下面这个模板，值你填：

```json
%(tpl)s
```

JSON 后面用两三句话说一下这一轮会怎么跑。"""


def nodoc_request_text(task):
    return NODOC_REQ % {"n": task["n"]}


def work_request_text(task):
    tpl = "{\n" + ",\n".join('  "%s": ""' % f for f in task["fields"]) + "\n}"
    return WORK_REQ % {"n": task["n"], "n1": task["n"] + 1, "tpl": tpl}


ARMS = {"doc": bare_request_text, "nodoc": nodoc_request_text, "work": work_request_text}
RW_ARMS = {"work"}          # 哪些档给可写工具
