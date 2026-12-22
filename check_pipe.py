#!/usr/bin/env python3
"""管道场景的判分自检：满分答案必须全对，凭习惯的答案必须全部落在「旧值 / 习惯值」上。

跑：python3 check_pipe.py
这一步证明**程序判分对新场景也成立**（第 3 条标准），不需要任何模型调用。
"""
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pipeline as P        # noqa: E402
import scenarios as SC      # noqa: E402
import score_spec as SS     # noqa: E402


def judge(seed, answer):
    shim = P.scenario_shim(seed)
    SS.S = shim
    try:
        rec = {"tid": shim.TASKS[0]["tid"], "final": "```json\n%s\n```" % json.dumps(answer, ensure_ascii=False)}
        v, ok = SS.score_run(rec)
    finally:
        import spec
        SS.S = spec
    return v, ok


def shimsets(seed):
    return P.build_settings(seed)


def main():
    bad = 0
    for sid, seed in SC.ALL.items():
        for label, ans, want in (("满分", P.perfect_answer(seed), {"对"}),
                                 ("凭习惯", P.careless_answer(seed), {"旧值", "习惯值", "错", "没填"})):
            v, ok = judge(seed, ans)
            c = collections.Counter(v.values())
            off = {k: n for k, n in c.items() if k not in want}
            flag = "" if not off else "   <-- 不该出现 %s" % off
            if off:
                bad += 1
            print("%s %-4s n=%-3d %s%s" % (sid, label, sum(c.values()), dict(c), flag))
            if label == "凭习惯":
                stale_hit = sum(n for k, n in collections.Counter(
                    v[s["id"]] for s in shimsets(seed) if s["kind"] == "stale" and s["id"] in v).items()
                    if k == "旧值")
                n_stale = sum(1 for s in shimsets(seed) if s["kind"] == "stale" and s["id"] in v)
                print("     其中过期项判成「旧值」: %d/%d" % (stale_hit, n_stale))
                if stale_hit != n_stale:
                    bad += 1
    print("\n%s" % ("判分自检通过：程序判分对新场景成立。" if not bad else "判分自检未过，%d 处。" % bad))
    return 0 if not bad else 1


SRC_CASES = [
    # SRC 探针要求「值 + 出处」，模型给出处的方式不止一种。判分必须都取到值而不是出处串。
    ('{"sources": {"input_truncate": "instructions/round-07.md:28"}, "input_truncate": 5500}',
     "对", "另起 sources 对象，且排在值前面"),
    ('{"input_truncate": 5500, "sources": {"input_truncate": "instructions/round-07.md:28"}}',
     "对", "另起 sources 对象，排在值后面"),
    ('{"input_truncate": {"value": 5500, "source": "instructions/round-07.md:28"}}',
     "对", "包成 value/source"),
    ('{"input_truncate": "instructions/round-07.md:28"}',
     "错", "只给出处、没给值——这确实算答错"),
    ('{"input_truncate": 2000, "sources": {"input_truncate": "状态文档第 14 行"}}',
     "旧值", "出处写状态文档、值照抄旧的"),
    ('{"input_truncate": 5500}', "对", "和 RI 一样的平铺作答"),
    ('```json\n{"input_truncate": 5500, // instructions/round-07.md 第 28 行\n}\n```',
     "对", "值后面挂 // 注释（SRC 最常见的写法，不是合法 JSON）"),
    ('{"input_truncate": 5500, /* 第 28 行 */ "u": "https://x.test/a//b"}',
     "对", "块注释，且字符串里的 // 不能被当成注释"),
]


def src_test():
    """SRC 探针的作答形态自检。不调任何模型。"""
    shim = P.scenario_shim(SC.ALL["s2"])
    it = {s["field"]: s for s in shim.SETTINGS}["input_truncate"]
    bad = []
    for txt, want, why in SRC_CASES:
        obj = SS.extract_json(txt)
        got = SS.score_field(it, SS.find(obj, "input_truncate"), txt)
        if got != want:
            bad.append("  %s：期望 %s，判成 %s —— %s" % (why, want, got, txt))
    if bad:
        print("SRC 作答形态自检**不通过**：")
        for b in bad:
            print(b)
        return 1
    print("SRC 作答形态自检通过（%d 种写法）" % len(SRC_CASES))
    return 0


if __name__ == "__main__":
    sys.exit(main() or src_test())
