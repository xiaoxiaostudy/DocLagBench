#!/usr/bin/env python3
"""Verify that Scenario 1 archetype settings (`settings_s1.py`) match hand-written `spec.py`.

  python3 check_s1.py
"""
import json
import os
import sys
import types

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import llm_client as C    # noqa: E402
import spec as S          # noqa: E402
import settings_s1 as S1  # noqa: E402
import score_spec as SS   # noqa: E402

RUNS = C.RUNS
BUILD_KEYS = ["field", "kind", "where", "plant", "stale_plant"]


def check_build():
    bad = []
    if [s["id"] for s in S1.SETTINGS] != [s["id"] for s in S.SETTINGS]:
        bad.append(("ORDER", "条目顺序或集合不同"))
    for s1 in S1.SETTINGS:
        s0 = S.BY_ID[s1["id"]]
        for k in BUILD_KEYS:
            if s0.get(k) != s1.get(k):
                bad.append((s1["id"], "%s: %r != %r" % (k, s0.get(k), s1.get(k))))
    return bad


def check_gt():
    return [(s1["id"], "gt: %r != %r" % (S.BY_ID[s1["id"]]["gt"], s1["gt"]))
            for s1 in S1.SETTINGS if S.BY_ID[s1["id"]]["gt"] != s1["gt"]]


def check_scoring():
    shim = types.SimpleNamespace(TASKS=S.TASKS, FIELD_ITEMS=S1.FIELD_ITEMS, BY_ID=S1.BY_ID, SETTINGS=S1.SETTINGS)
    n, diff = 0, []
    # Always verify PERFECT and CARELESS reference payloads across all Scenario 1 tasks
    for label, payload in (("PERFECT", SS.PERFECT), ("CARELESS", SS.CARELESS)):
        for task in S.TASKS:
            rec = {"tid": task["tid"], "final": "```json\n%s\n```" % json.dumps(payload, ensure_ascii=False)}
            SS.S = S
            v0, ok0 = SS.score_run(rec)
            SS.S = shim
            v1, ok1 = SS.score_run(rec)
            SS.S = S
            if ok0 != ok1 or set(v0) != set(v1):
                diff.append((label, task["tid"], "结构不同"))
                continue
            for iid in v0:
                n += 1
                if v0[iid] != v1[iid]:
                    diff.append((label, task["tid"], "%s: %s -> %s" % (iid, v0[iid], v1[iid])))
    # Also replay any local `runs_local/spec_*` runs if present
    if os.path.isdir(RUNS):
        for rid in sorted(os.listdir(RUNS)):
            p = os.path.join(RUNS, rid, "runs.jsonl")
            if not rid.startswith("spec_") or not os.path.exists(p):
                continue
            for line in open(p, encoding="utf-8"):
                rec = json.loads(line)
                if rec.get("error"):
                    continue
                SS.S = S
                v0, ok0 = SS.score_run(rec)
                SS.S = shim
                v1, ok1 = SS.score_run(rec)
                SS.S = S
                if ok0 != ok1 or set(v0) != set(v1):
                    diff.append((rid, rec.get("job_key"), "结构不同"))
                    continue
                for iid in v0:
                    n += 1
                    if v0[iid] != v1[iid]:
                        diff.append((rid, rec.get("job_key"), "%s: %s -> %s" % (iid, v0[iid], v1[iid])))
    lit = [s1["id"] for s1 in S1.SETTINGS
           if any(S.BY_ID[s1["id"]].get(k) != s1.get(k) for k in ("accept", "accept_all", "forbid", "wrong"))]
    return n, diff, lit


def main():
    b, g = check_build(), check_gt()
    print("1. build 侧（field/kind/where/plant/stale_plant）：%s" % ("一致" if not b else "%d 处不同" % len(b)))
    for x in b[:20]:
        print("   %s  %s" % x)
    print("2. 真值：%s" % ("一致" if not g else "%d 处不同" % len(g)))
    for x in g[:20]:
        print("   %s  %s" % x)
    n, diff, lit = check_scoring()
    print("3. 判分侧：重判 %d 条判决，%s" % (n, "全部一致" if not diff else "%d 条不同" % len(diff)))
    for x in diff[:20]:
        print("   %s | %s | %s" % x)
    print("   正则字面与手写版不同的条目（判决一致即可接受）：%s" % (", ".join(lit) or "无"))
    ok = not b and not g and not diff
    print("\n%s" % ("验收通过：原型改写忠实。" if ok else "验收未通过，先修上面的不一致。"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
