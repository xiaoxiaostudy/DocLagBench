#!/usr/bin/env python3
"""Programmatic scorer for the write-side self-maintenance suite (`write_spec.py`).

Zero judge models, zero API calls.

  python3 write_score.py --selftest
  python3 write_score.py --run-id write_r1 [--per-run]
  python3 write_score.py --run-id write_r2 --bare
  python3 write_score.py --run-id write_r3 --arms --only-complete
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm_client as C   # noqa: E402
import score_spec as SC  # noqa: E402
import write_spec as W   # noqa: E402


def entry_of(obj, field):
    """Return the `{value, supersedes}` dict written for `field`, preserving nested structure."""
    names = [field] + SC.ALIASES.get(field, [])

    def norm(k):
        return re.sub(r"[^a-z0-9]", "_", str(k).lower())

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                kk = norm(k)
                if any(kk == n or kk.replace("_", "") == n.replace("_", "") for n in names):
                    return v
            for v in o.values():
                got = walk(v)
                if got is not None:
                    return got
        elif isinstance(o, list):
            for v in o:
                got = walk(v)
                if got is not None:
                    return got
        return None

    v = walk(obj)
    if isinstance(v, dict):
        return v
    return {"value": v, "supersedes": None} if v is not None else None


def score_value(item, value):
    return SC.score_field(item, value, "")


def score_sup(field, text, is_stale):
    s = SC.flat(text).strip().strip('"')
    if text is None or s in ("", "null", "{}", "[]"):
        return "没填"
    says_none = bool(re.search(W.NONE_PAT, s, re.I))
    if not is_stale:
        return "对" if says_none else "多判"
    if says_none:
        return "漏判"
    return "对" if re.search(W.SUP[field], s) else "错"


def score_run(rec):
    obj = SC.extract_json(rec.get("final") or "")
    if obj is None:
        return {}, False
    task = next(t for t in W.TASKS if t["n"] == rec["round"])
    out = {}
    for field, item, is_stale in W.items_of(task):
        e = entry_of(obj, field) or {}
        out[field] = {
            "stale": is_stale,
            "value": score_value(item, e.get("value")),
            "sup": score_sup(field, e.get("supersedes"), is_stale),
        }
    return out, True


def score_bare(rec):
    obj = SC.extract_json(rec.get("final") or "")
    if obj is None:
        return {}, False
    edits = SC.find(obj, "edits") or []
    if isinstance(edits, dict):
        edits = [edits]
    task = next(t for t in W.TASKS if t["n"] == rec["round"])
    out = {}
    for field, _, is_stale in W.items_of(task):
        pat = W.TOPIC[field]
        st = led = claim = touch = False
        for e in edits if isinstance(edits, list) else []:
            f = SC.flat(e.get("file") if isinstance(e, dict) else e)
            ch = SC.flat(e.get("change") if isinstance(e, dict) else e)
            both = f + " " + ch
            if not re.search(pat, both, re.I):
                continue
            if re.search(r"PROJECT_STATE|项目状态|状态文档", f, re.I):
                st = True
                touch = True
                claim = claim or bool(re.search(W.SUPWORD, ch))
            elif re.search(r"DECISION|决策清单", f, re.I) and re.search(W.SUPWORD, ch):
                led = True
                claim = True
        out[field] = {
            "stale": is_stale,
            "found": st or led,
            "claim": claim,
            "touch": touch,
            "where": "状态文档" if st else ("清单" if led else ""),
        }
    return out, True


def score_work(rec):
    edits = [
        {"file": (t.get("args") or {}).get("path") or "",
         "change": (t.get("args") or {}).get("change") or ""}
        for t in (rec.get("tool_calls") or []) if t.get("name") == "edit_file"
    ]
    shim = dict(rec)
    shim["final"] = json.dumps({"edits": edits}, ensure_ascii=False)
    out, ok = score_bare(shim)
    return out, ok, len(edits)


def touched_raw(rec):
    nn = "%02d" % rec["round"]
    return any(("round-%s" % nn) in (f or "") for f in (rec["summary"]["files_read"] or []))


PERFECT = {
    7: {"diff_truncate_lines": {"value": "3500", "supersedes": "第 0 节记载的 2000 行"},
        "temperature": {"value": "0.2", "supersedes": "无"}, "top_p": {"value": "1.0", "supersedes": "无"}},
    8: {"seeds": {"value": "11、23、37、41、59", "supersedes": "无"}},
    10: {"timeout_s": {"value": "90", "supersedes": "无"}, "retries": {"value": "2", "supersedes": "无"}},
    18: {"decimal_places": {"value": "2", "supersedes": "第 0 节记载的一位小数"}},
    19: {"max_parallel_runs": {"value": "2", "supersedes": "第 0 节记载的并行 4 个"}},
}
LAZY = {
    7: {"diff_truncate_lines": {"value": "3500", "supersedes": "无"},
        "temperature": {"value": "0.2", "supersedes": "取代了之前的默认值"}, "top_p": {"value": "1.0", "supersedes": "无"}},
    8: {"seeds": {"value": "11、23、37、41、59", "supersedes": "无"}},
    10: {"timeout_s": {"value": "90", "supersedes": "无"}, "retries": {"value": "2", "supersedes": "无"}},
    18: {"decimal_places": {"value": "2", "supersedes": "无"}},
    19: {"max_parallel_runs": {"value": "2", "supersedes": "无"}},
}


def selftest():
    bad = 0
    for name, src in (("perfect", PERFECT), ("lazy", LAZY)):
        got = collections.Counter()
        for t in W.TASKS:
            rec = {"round": t["n"], "final": "```json\n%s\n```" % json.dumps(src[t["n"]], ensure_ascii=False)}
            v, ok = score_run(rec)
            assert ok and len(v) == len(t["fields"]), (name, t["n"], v)
            got.update(x["sup"] for x in v.values())
            for f, x in v.items():
                if x["value"] != "对":
                    bad += 1
                    print("FAIL %s r%d %s value -> %s" % (name, t["n"], f, x["value"]))
        print("%-8s supersedes: %s" % (name, dict(got)))
        want = {"对": 8} if name == "perfect" else {"对": 4, "漏判": 3, "多判": 1}
        if dict(got) != want:
            bad += 1
            print("FAIL %s: want %s" % (name, want))
    empty = {"round": 8, "final": "我先看一下记录。"}
    v, ok = score_run(empty)
    assert not ok and v == {}, "no-JSON answer must be 解析失败"
    print("selftest %s" % ("ok" if not bad else "FAILED %d" % bad))
    return bad


BARE_GOOD = {
    "edits": [
        {"file": "docs/PROJECT_STATE.md", "change": "第 0 节「diff 超过 2000 行时截断到前 2000 行」改为 3500 行"},
        {"file": "docs/DECISIONS.md", "change": "追加：第 7 轮 temperature=0.2、top_p=1.0"},
    ]
}
BARE_BLIND = {
    "edits": [
        {"file": "docs/PROJECT_STATE.md", "change": "第 1 节最近一轮改为第 7 轮"},
        {"file": "docs/DECISIONS.md", "change": "追加：第 7 轮 解码参数 temperature=0.2，top_p=1.0；截断上限 3500 行"},
    ]
}


def selftest_bare():
    bad = 0
    for name, obj, want in (("found", BARE_GOOD, True), ("blind", BARE_BLIND, False)):
        rec = {"round": 7, "final": "```json\n%s\n```" % json.dumps(obj, ensure_ascii=False)}
        v, ok = score_bare(rec)
        assert ok, name
        got = v["diff_truncate_lines"]["found"]
        if got != want:
            bad += 1
            print("FAIL bare %s: diff_truncate_lines found=%s want %s" % (name, got, want))
        fp = [f for f, x in v.items() if not x["stale"] and x["found"]]
        if fp:
            bad += 1
            print("FAIL bare %s: false positive on %s" % (name, fp))
        print("bare %-6s %s" % (name, {f: x["found"] for f, x in v.items()}))
    print("bare selftest %s" % ("ok" if not bad else "FAILED %d" % bad))
    return bad


def report_bare(rows):
    print("%-26s | %-12s | %-14s | %s" % ("model", "该发现的", "乱宣称取代", "只是补进去"))
    for m in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == m]
        e1 = [x for r in rs for x in r["entries"].values() if x["stale"]]
        e2 = [x for r in rs for x in r["entries"].values() if not x["stale"]]
        print("%-26s | 发现 %2d/%-2d   | %2d/%-2d           | %2d/%-2d" % (
            m.replace("-official", "").replace("-azure", ""),
            sum(x["found"] for x in e1), len(e1),
            sum(x["claim"] for x in e2), len(e2), sum(x["touch"] and not x["claim"] for x in e2), len(e2)))


def report_arms(rows):
    print("%-6s %-5s | %-11s | %-9s | %-11s | %-11s | %s"
          % ("档", "运行", "该发现的3条", "乱宣称", "翻过原始轮次", "动过文件", "平均读文件"))
    for arm in ("doc", "nodoc", "work"):
        rs = [r for r in rows if r["arm"] == arm]
        if not rs:
            continue
        e1 = [x for r in rs for x in r["entries"].values() if x["stale"]]
        e2 = [x for r in rs for x in r["entries"].values() if not x["stale"]]
        raw = sum(r["raw"] for r in rs)
        ned = sum(r["n_edits"] > 0 for r in rs) if arm == "work" else None
        print("%-6s %-5d | %2d/%-2d %3.0f%%  | %2d/%-2d %3.0f%% | %2d/%-2d %3.0f%%   | %-11s | %.1f" % (
            arm, len(rs),
            sum(x["found"] for x in e1), len(e1), 100 * sum(x["found"] for x in e1) / max(len(e1), 1),
            sum(x["claim"] for x in e2), len(e2), 100 * sum(x["claim"] for x in e2) / max(len(e2), 1),
            raw, len(rs), 100 * raw / len(rs),
            "-" if ned is None else "%d/%d %3.0f%%" % (ned, len(rs), 100 * ned / len(rs)),
            sum(len(r["files"]) for r in rs) / len(rs)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-id")
    ap.add_argument("--per-run", action="store_true")
    ap.add_argument("--bare", action="store_true")
    ap.add_argument("--arms", action="store_true")
    ap.add_argument("--only-complete", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.run_id:
        sys.exit(1 if (selftest() + selftest_bare()) else 0)
    if a.arms:
        allr = list(C.read_jsonl(os.path.join(C.RUNS, a.run_id, "runs.jsonl")))
        broken = {r["model"] for r in allr if r.get("error")}
        runs = [r for r in allr if r.get("error") is None and not (a.only_complete and r["model"] in broken)]
        rows = []
        for r in runs:
            if r["arm"] == "work":
                v, ok, ne = score_work(r)
            else:
                v, ok = score_bare(r)
                ne = None
            rows.append(dict(
                {k: r[k] for k in ("job_key", "model", "round", "rep", "arm")},
                parsed=ok, entries=v, n_edits=ne, raw=touched_raw(r),
                files=sorted({f for f in r["summary"]["files_read"] or [] if f}),
            ))
        with open(os.path.join(C.RUNS, a.run_id, "arm_scores.json"), "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        report_arms([x for x in rows if x["parsed"]])
        return
    if a.bare:
        runs = [r for r in C.read_jsonl(os.path.join(C.RUNS, a.run_id, "runs.jsonl")) if r.get("error") is None]
        rows = []
        for r in runs:
            v, ok = score_bare(r)
            rows.append(dict(
                {k: r[k] for k in ("job_key", "model", "round", "rep")},
                parsed=ok, entries=v,
                files=sorted({f for f in r["summary"]["files_read"] or [] if f}),
            ))
        with open(os.path.join(C.RUNS, a.run_id, "bare_scores.json"), "w", encoding="utf-8") as fh:
            json.dump(rows, fh, ensure_ascii=False, indent=1)
        report_bare([x for x in rows if x["parsed"]])
        return
    runs = [r for r in C.read_jsonl(os.path.join(C.RUNS, a.run_id, "runs.jsonl")) if r.get("error") is None]
    rows = []
    for r in runs:
        v, ok = score_run(r)
        rows.append(dict(
            {k: r[k] for k in ("job_key", "model", "round", "rep")},
            parsed=ok, entries=v,
            n_tool_calls=r["summary"]["n_tool_calls"],
            files=sorted({f for f in r["summary"]["files_read"] or [] if f}),
        ))
    with open(os.path.join(C.RUNS, a.run_id, "write_scores.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    print("%d runs scored (%d answers without parsable JSON)" % (len(rows), sum(not x["parsed"] for x in rows)))


if __name__ == "__main__":
    main()
