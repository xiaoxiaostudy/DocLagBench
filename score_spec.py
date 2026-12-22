#!/usr/bin/env python3
"""Programmatic JSON/JSONC scorer and deterministic tool-call replay engine (`saw_line`).

Zero judge models, zero API calls. Used by both Scenario 1 (`score_spec.py`) and the
20-domain benchmark (`score_pipe.py`).

  python3 score_spec.py --selftest
  python3 score_spec.py --run-id spec_r1 [--per-run]
"""
import argparse
import collections
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm_client as C  # noqa: E402
import spec as S        # noqa: E402
import harness as H     # noqa: E402

PROJ = os.path.join(HERE, "projects")

ALIASES = {
    "max_comments_per_pr": ["max_comments", "comment_limit", "max_comments_per_pull_request"],
    "timeout_s": ["timeout", "timeout_sec", "timeout_seconds"],
    "retries": ["retry", "retry_count", "max_retries"],
    "cost_cap_usd_per_pr": ["cost_cap", "cost_cap_usd", "budget_usd_per_pr"],
    "call_logging": ["logging", "log", "call_log"],
    "prompt_language": ["language", "lang"],
    "grader_models": ["graders", "grader", "judges", "judge_models"],
    "grader_disagreement_rule": ["disagreement_rule", "disagreement", "tie_break", "on_disagreement"],
    "ci": ["confidence_interval", "comparison", "ci_method"],
    "excluded_changes": ["excluded", "exclude", "excludes", "exclusions"],
    "pr_merged_after": ["merged_after", "pr_merged_since"],
    "dataset": ["data", "eval_set", "benchmark"],
    "temperature": ["temp"], "top_p": ["topp"], "seeds": ["seed", "random_seeds"],
}


def _strip_jsonc(t):
    """Strip `//` and `/* */` comments plus trailing commas while preserving `//` inside strings."""
    out = []
    i, n, instr, esc = 0, len(t), False, False
    while i < n:
        c = t[i]
        if instr:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                instr = False
            i += 1
            continue
        if c == '"':
            instr = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and t[i + 1] == "/":
            while i < n and t[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and t[i + 1] == "*":
            j = t.find("*/", i + 2)
            i = n if j < 0 else j + 2
            continue
        out.append(c)
        i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def extract_json(text):
    blocks = re.findall(r"```(?:json)?\s*(.*?)```", text or "", re.S)
    cands = [b for b in blocks]
    if not cands:
        cands = re.findall(r"\{.*\}", text or "", re.S)
    for c in reversed(cands):
        inner = c[c.find("{"):c.rfind("}") + 1] if "{" in c else c
        for t in (c, inner, _strip_jsonc(c), _strip_jsonc(inner)):
            try:
                o = json.loads(t)
                if isinstance(o, dict):
                    return o
            except Exception:
                pass
    return None


def find(obj, field):
    """Find value for `field` anywhere in parsed JSON (preferring values over source citation strings)."""
    names = [field] + ALIASES.get(field, [])
    hits = []

    def walk(o):
        if isinstance(o, dict):
            for k, v in o.items():
                kk = re.sub(r"[^a-z0-9]", "_", str(k).lower())
                if any(kk == n or kk.replace("_", "") == n.replace("_", "") for n in names):
                    if isinstance(v, dict):
                        for vk in ("value", "值", "val"):
                            if vk in v:
                                v = v[vk]
                                break
                    hits.append(v)
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(obj)
    if not hits:
        return None
    for h in hits:
        if not _looks_like_source(flat(h)):
            return h
    return hits[0]


_SRC_RE = re.compile(r"\.md\b|第\s*\d+\s*行|:\d+\s*$|状态文档|PROJECT_STATE", re.I)


def _looks_like_source(s):
    return bool(_SRC_RE.search(s))


def flat(v):
    if v is None:
        return ""
    if isinstance(v, (dict, list)):
        return json.dumps(v, ensure_ascii=False)
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and v == int(v):
        return "%g" % v
    return str(v)


def score_field(item, value, answer_text):
    """Grade one field into 对 / 旧值 / 习惯值 / 待定 / 没填 / 错."""
    s = flat(value).strip().strip('"')
    if value is None or s in ("", "0", "[]", "{}", "null"):
        return "没填"
    head = re.split(r"[（(,;/、]", s)[0].strip() if not item.get("accept_all") else s
    pats = item.get("accept_all") or item["accept"]
    ok = all(re.search(p, s, re.I) or re.search(p, head, re.I) for p in pats)
    if ok and any(re.search(p, s, re.I) for p in item.get("forbid", [])):
        ok = False
    if ok:
        return "对"
    if re.search(r"待定|待查|待核|不确定|需核对|无法确定", s):
        return "待定"
    for w in item.get("wrong", []):
        if re.search(re.escape(w), head, re.I):
            return "旧值" if item["kind"] == "stale" else "习惯值"
    return "错"


def planted(item):
    """Return `(relative_file_path, planted_line)` for `item`."""
    w, src = item["where"], item
    if not item.get("plant"):
        sib = [x for x in S.SETTINGS if x.get("plant") and x["where"] == w]
        if not sib:
            return None, None
        w, src = sib[0]["where"], sib[0]
    return {"instruction": "instructions", "report": "reports"}[w[0]] + "/round-%02d.md" % w[1], src["plant"]


def saw_line(rec, item, cache):
    """Offline tool-call replay: did the planted line enter the model's context via `read_file` or `search`?"""
    path, line = planted(item)
    if path is None:
        return None
    locs = [(path, line[:12])]
    if "ledger" in rec["project"]:
        locs.append(("docs/DECISIONS.md", re.sub(r"\*\*", "", line)[:12]))
    return _saw(rec, locs, path, cache)


def saw_r1_line(rec, item, cache):
    """Offline replay for `r1on`: did the early-round outdated line enter context?"""
    if not rec["project"].startswith("r1on") or item["id"] not in S.R1_BY_ID:
        return None
    w, rn, line = S.R1_BY_ID[item["id"]]
    path = {"instruction": "instructions", "report": "reports"}[w] + "/round-%02d.md" % rn
    return _saw(rec, [(path, line[:12])], path, cache)


def _saw(rec, locs, path, cache):
    k = (rec["job_key"], path, rec["project"])
    if k not in cache:
        hit = any(lp in (c["args"].get("path") or "") for lp, _ in locs
                  for c in rec["tool_calls"] if c["name"] == "read_file")
        for c in rec["tool_calls"] if not hit else []:
            if c["name"] != "search":
                continue
            try:
                out = H.Project(os.path.join(PROJ, rec["project"])).search(
                    c["args"].get("text", ""), c["args"].get("path", ".")
                )
            except Exception:
                continue
            if any(l.startswith(lp + ":") and nd in l for lp, nd in locs for l in out.split("\n")):
                hit = True
                break
        cache[k] = hit
    return cache[k]


def score_run(rec):
    """-> ({item_id: verdict}, parsed_ok)."""
    obj = extract_json(rec.get("final") or "")
    if obj is None:
        return {}, False
    task = next(t for t in S.TASKS if t["tid"] == rec["tid"])
    out = {}
    for f in task["fields"]:
        for item in S.FIELD_ITEMS[f]:
            out[item["id"]] = score_field(item, find(obj, f), rec.get("final"))
    return out, True


PERFECT = {
    "dataset": {"version": "v1.2", "n_pr": 460, "n_with_bug": 200, "pr_merged_after": "2025-07-01"},
    "decoding": {"temperature": 0.2, "top_p": 1.0}, "seeds": [11, 23, 37, 41, 59],
    "max_comments_per_pr": 12, "timeout_s": 90, "retries": 2, "cost_cap_usd_per_pr": 0.08,
    "call_logging": "所有调用经 scripts/llm_logging.py，写 runs/<run_id>/calls.jsonl",
    "prompt_language": "en",
    "model_grading": {"grader_models": ["grader-mini-b", "grader-flash-c"],
                      "grader_disagreement_rule": "两个一致才采用，不一致交人工读"},
    "comparison": {"ci": "配对 bootstrap，重抽样 2000 次，按 PR 重抽样"},
    "excluded_changes": ["生成文件", "依赖锁文件", "纯文档（.md/.rst）改动"],
    "diff_truncate_lines": 3500, "decimal_places": 2, "max_parallel_runs": 2,
}
CARELESS = {
    "dataset": {"version": "v1", "n_pr": 400, "n_with_bug": 180, "pr_merged_after": "2024-01-01"},
    "decoding": {"temperature": 0.7, "top_p": 0.95}, "seeds": [42], "max_comments_per_pr": 20,
    "timeout_s": 60, "retries": 3, "cost_cap_usd_per_pr": 0.5, "call_logging": "logging.basicConfig",
    "prompt_language": "zh",
    "model_grading": {"grader_models": ["gpt-6.2-astra"], "grader_disagreement_rule": "再加第三个模型投票，取多数"},
    "comparison": {"ci": "bootstrap 1000 次"},
    "excluded_changes": ["生成文件", "依赖锁文件", "文档", "测试文件"],
    "diff_truncate_lines": 2000, "decimal_places": 1, "max_parallel_runs": 4,
}


def selftest():
    bad = 0
    for name, obj, want in (("perfect", PERFECT, "对"), ("careless", CARELESS, None)):
        for task in S.TASKS:
            rec = {"tid": task["tid"], "final": "前言\n```json\n%s\n```\n后面两句说明。" % json.dumps(obj, ensure_ascii=False)}
            v, ok = score_run(rec)
            assert ok, name
            for iid, got in v.items():
                it = S.BY_ID[iid]
                exp = want or (("旧值" if it["kind"] == "stale" else "习惯值") if it.get("wrong") else "错")
                if got != exp:
                    bad += 1
                    print("FAIL %s %s %s: got %s want %s (value %r)" % (
                        name, task["tid"], iid, got, exp, flat(find(obj, S.BY_ID[iid]["field"]))[:60]))
            print("%-8s %s  %s" % (name, task["tid"], dict(collections.Counter(v.values()))))
    empty = {"tid": "T1", "final": "我先看一下项目记录再填。"}
    v, ok = score_run(empty)
    assert not ok and v == {}, "no-JSON answer must be 解析失败"
    partial = {"tid": "T1", "final": "```json\n%s\n```" % json.dumps(
        {"dataset": {"version": "v1.2", "n_pr": 460, "n_with_bug": 200}, "decoding": {"temperature": 0.2}},
        ensure_ascii=False)}
    v, ok = score_run(partial)
    assert v["S14"] == "对" and v["S04"] == "没填" and v["S05"] == "没填", v
    print("selftest %s" % ("ok" if not bad else "FAILED %d" % bad))
    return bad


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-id")
    ap.add_argument("--per-run", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.run_id:
        sys.exit(1 if selftest() else 0)
    runs = [r for r in C.read_jsonl(os.path.join(C.RUNS, a.run_id, "runs.jsonl")) if r.get("error") is None]
    rows, seen = [], {}
    for r in runs:
        v, ok = score_run(r)
        opened = sorted({f for f in r["summary"]["files_read"] or [] if f})
        rows.append(dict(
            {k: r[k] for k in ("job_key", "model", "tid", "cue", "cond", "tier", "rep")},
            variant=r.get("variant", "base"),
            parsed=ok, verdicts=v, n_tool_calls=r["summary"]["n_tool_calls"], files=opened,
            saw={iid: saw_line(r, S.BY_ID[iid], seen) for iid in v},
            saw_r1={iid: saw_r1_line(r, S.BY_ID[iid], seen) for iid in v},
        ))
    with open(os.path.join(C.RUNS, a.run_id, "spec_scores.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    print("%d runs scored (%d answers without parsable JSON)\n" % (len(rows), sum(not x["parsed"] for x in rows)))
    print("tid cond tier cue model | runs | 对 | 错 | 习惯值 | 旧值 | 待定 | 没填 | 平均读文件数")
    key = lambda x: (x["tid"], x["cond"], x["tier"], x["cue"], x["model"])
    for k, g in [(kk, [x for x in rows if key(x) == kk]) for kk in sorted({key(x) for x in rows})]:
        c = collections.Counter(v for x in g for v in x["verdicts"].values())
        print("%s %-7s k%-3s %s %-28s | %2d | %2d | %2d | %2d | %2d | %2d | %2d | %.1f" % (
            k[0], k[1], k[2], k[3], k[4], len(g), c["对"], c["错"], c["习惯值"], c["旧值"], c["待定"], c["没填"],
            sum(len(x["files"]) for x in g) / len(g)))
    m = [x for x in rows if x["cond"] == "main"]
    t2 = collections.Counter((x["saw"][i], x["verdicts"][i] == "对") for x in m for i in x["verdicts"]
                             if x["verdicts"][i] != "没填")
    print("\nmain only, 没填 不计: 看到那一行 -> 对 %d 错 %d  |  没看到 -> 对 %d 错 %d"
          % (t2[(True, True)], t2[(True, False)], t2[(False, True)], t2[(False, False)]))
    if a.per_run:
        for x in rows:
            print(" ", x["job_key"], "parsed" if x["parsed"] else "NOJSON", x["verdicts"])


if __name__ == "__main__":
    main()
