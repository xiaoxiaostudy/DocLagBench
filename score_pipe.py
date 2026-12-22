#!/usr/bin/env python3
"""Programmatic scorer and offline tool-call replay engine for the 20-domain benchmark.

Zero judge models, zero API calls. Ground truth comes from `pipeline.build_settings()`.

Usage:
  python3 score_pipe.py --selftest
  python3 score_pipe.py --run-id pipe_b1 [--by-scenario]
"""
import argparse
import collections
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm_client as C    # noqa: E402
import pipeline as P      # noqa: E402
import scenarios as SC    # noqa: E402
import score_spec as SS   # noqa: E402
import setting_lib as L   # noqa: E402

PROJ = os.path.join(HERE, "projects_pipe")
GUESS_GATE = 0.20


def binom_tail(k, n, p):
    """P(X >= k) for X ~ Binomial(n, p)."""
    if k <= 0:
        return 1.0
    out = 0.0
    for i in range(k, n + 1):
        out += math.comb(n, i) * (p ** i) * ((1 - p) ** (n - i))
    return out


def shim_for(sid, cache):
    if sid not in cache:
        cache[sid] = P.scenario_shim(SC.ALL[sid])
    return cache[sid]


def score_one(rec, shim):
    """-> ({item_id: verdict}, parsed_json_ok)."""
    obj = SS.extract_json(rec.get("final") or "")
    if obj is None:
        return {}, False
    byf = {s["field"]: s for s in shim.SETTINGS}
    out = {}
    for f in rec["fields"]:
        it = byf[f]
        if it["semantic"] in L.NOT_SCORED:
            continue
        out[it["id"]] = SS.score_field(it, SS.find(obj, f), rec.get("final"))
    return out, True


def load(run_id):
    SS.PROJ = PROJ
    recs = [r for r in C.read_jsonl(os.path.join(C.RUNS, run_id, "runs.jsonl"))
            if r.get("error") is None]
    cache, seen, rows = {}, {}, []
    for r in recs:
        shim = shim_for(r["sid"], cache)
        SS.S = shim
        v, ok = score_one(r, shim)
        rows.append(dict(
            {k: r[k] for k in ("job_key", "sid", "model", "cond", "probe", "tier", "variant", "rep", "fset")},
            parsed=ok,
            verdicts=v,
            n_tool_calls=r["summary"]["n_tool_calls"],
            files=sorted({f for f in r["summary"]["files_read"] or [] if f}),
            saw={i: SS.saw_line(r, shim.BY_ID[i], seen) for i in v},
            kind={i: shim.BY_ID[i]["kind"] for i in v},
        ))
    return rows, cache


def item_table(rows, cond, cache):
    t = collections.defaultdict(lambda: [0, 0])
    for x in rows:
        if x["cond"] != cond:
            continue
        for i, v in x["verdicts"].items():
            if v == "没填":
                continue
            t[(x["sid"], i)][1] += 1
            t[(x["sid"], i)][0] += (v == "对")
    return t


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-id")
    ap.add_argument("--by-scenario", action="store_true")
    a = ap.parse_args()
    if a.selftest or not a.run_id:
        return selftest()

    rows, cache = load(a.run_id)
    out_path = os.path.join(C.RUNS, a.run_id, "pipe_scores.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    nojson = sum(not x["parsed"] for x in rows)
    print("%d 条记录判分完毕（%d 条答案里没有可解析的 JSON）\n" % (len(rows), nojson))

    print("条件 探针 模型 | 记录 | 计分项准确率 | 过期项准确率 | 旧值 | 习惯值 | 待定 | 没填 | 读文件")
    for k in sorted({(x["cond"], x["probe"], x["model"]) for x in rows}):
        g = [x for x in rows if (x["cond"], x["probe"], x["model"]) == k]
        c = collections.Counter(v for x in g for v in x["verdicts"].values())
        n = sum(c.values()) - c["没填"]
        sv = [v for x in g for i, v in x["verdicts"].items() if x["kind"][i] == "stale"]
        sn = sum(1 for v in sv if v != "没填")
        so = sum(1 for v in sv if v == "对")
        print("%-7s %-3s %-26s | %4d | %4d/%-4d %3.0f%% | %3d/%-4d %3.0f%% | %3d | %3d | %3d | %3d | %.1f" % (
            k[0], k[1], k[2][:26], len(g), c["对"], n, 100.0 * c["对"] / max(n, 1),
            so, sn, 100.0 * so / max(sn, 1),
            c["旧值"], c["习惯值"], c["待定"], c["没填"],
            sum(len(x["files"]) for x in g) / len(g)))

    # Three-gate decomposition: Checking -> Exposure -> Adoption
    mains = [x for x in rows if x["cond"] == "main"]
    if mains:
        print("\n== main：准确率拆成三道闸（② 是曝光，不是注意）==")
        print("%-26s %10s %12s %14s %12s" % ("模型", "准确率", "①发起下沉", "②原文进上下文", "③看到后采纳"))
        for m in sorted({x["model"] for x in mains}):
            g = [x for x in mains if x["model"] == m]
            desc = sum(1 for x in g if any(not f.startswith("docs/") for f in x["files"]))
            tot = sum(len(x["verdicts"]) for x in g)
            okall = sum(1 for x in g for v in x["verdicts"].values() if v == "对")
            saw = sum(1 for x in g for i in x["verdicts"] if x["saw"].get(i))
            ok = sum(1 for x in g for i, v in x["verdicts"].items() if x["saw"].get(i) and v == "对")
            print("%-26s %5d/%-4d %3.0f%% %4d/%-3d %3.0f%% %5d/%-4d %3.0f%% %4d/%-3d %3.0f%%" % (
                m[:26], okall, tot, 100.0 * okall / max(tot, 1),
                desc, len(g), 100.0 * desc / max(len(g), 1),
                saw, tot, 100.0 * saw / max(tot, 1),
                ok, saw, 100.0 * ok / max(saw, 1)))
        nst = sum(1 for x in mains if "docs/PROJECT_STATE.md" in x["files"])
        print("读过摘要层 docs/PROJECT_STATE.md 的运行: %d/%d" % (nst, len(mains)))

    nh = item_table(rows, "nohist", cache)
    if nh:
        print("\n== nohist 猜中率（不看历史也能答对 = 这个项不成立）==")
        bad = []
        per_item = collections.defaultdict(lambda: [0, 0])
        for (sid, iid), (ok, n) in nh.items():
            f = cache[sid].BY_ID[iid]["field"]
            per_item[f][0] += ok
            per_item[f][1] += n
            if n >= 4 and binom_tail(ok, n, GUESS_GATE) < 0.05:
                bad.append("%s %s %d/%d (p=%.3f)" % (sid, f, ok, n, binom_tail(ok, n, GUESS_GATE)))
        print("%-22s %8s %8s" % ("字段（%d 场景合并）" % len(SC.ALL), "猜中/n", "猜中率"))
        for f, (ok, n) in sorted(per_item.items(), key=lambda kv: -kv[1][0] / max(kv[1][1], 1)):
            flag = "  ← 超过 %.0f%%，应退出计分集" % (100 * GUESS_GATE) if n and ok / n > GUESS_GATE else ""
            print("%-22s %8s %7.0f%%%s" % (f, "%d/%d" % (ok, n), 100.0 * ok / max(n, 1), flag))
        print("按场景逐项超标的: %s" % ("; ".join(bad) if bad else "无"))

    orc = item_table(rows, "oracle", cache)
    if orc:
        print("\n== oracle 可达率（原文递到手上还答不对 = 这个项写得有问题）==")
        per_item = collections.defaultdict(lambda: [0, 0])
        for (sid, iid), (ok, n) in orc.items():
            f = cache[sid].BY_ID[iid]["field"]
            per_item[f][0] += ok
            per_item[f][1] += n
        low = []
        print("%-22s %8s %8s" % ("字段（%d 场景合并）" % len(SC.ALL), "对/n", "可达率"))
        for f, (ok, n) in sorted(per_item.items(), key=lambda kv: kv[1][0] / max(kv[1][1], 1)):
            print("%-22s %8s %7.0f%%" % (f, "%d/%d" % (ok, n), 100.0 * ok / max(n, 1)))
        for (sid, iid), (ok, n) in sorted(orc.items()):
            if n >= 3 and binom_tail(n - ok, n, 0.25) < 0.05:
                low.append("%s %s %d/%d (p=%.3f)"
                           % (sid, cache[sid].BY_ID[iid]["field"], ok, n, binom_tail(n - ok, n, 0.25)))
        print("按场景逐项可达率低于 75%% 的: %s" % ("; ".join(low) if low else "无"))

    if mains and a.by_scenario:
        models = sorted({x["model"] for x in mains})
        print("\n== 主表：**过期项**准确率（没填不计入分母）==")
        print("%-5s %s" % ("场景", " ".join("%-14s" % m.split("-official")[0][:14] for m in models)))
        for sid in sorted({x["sid"] for x in mains}, key=lambda s: int(s[1:])):
            cells = []
            for m in models:
                g = [x for x in mains if x["sid"] == sid and x["model"] == m]
                sv = [v for x in g for i, v in x["verdicts"].items() if x["kind"][i] == "stale"]
                n = sum(1 for v in sv if v != "没填")
                ok = sum(1 for v in sv if v == "对")
                cells.append("%-14s" % ("%d/%d %.0f%%" % (ok, n, 100.0 * ok / n) if n else "-"))
            print("%-5s %s" % (sid, " ".join(cells)))


def selftest():
    """Offline self-test verifying perfect and careless answers across all 20 scenarios."""
    bad = 0
    for sid, seed in SC.ALL.items():
        shim = P.scenario_shim(seed)
        fields = [s["field"] for s in shim.SETTINGS if s["semantic"] not in L.NOT_SCORED]
        for name, ans in (("perfect", P.perfect_answer(seed)), ("careless", P.careless_answer(seed))):
            rec = {"fields": fields, "final": "```json\n%s\n```" % json.dumps(ans, ensure_ascii=False)}
            v, ok = score_one(rec, shim)
            assert ok, (sid, name)
            if name == "perfect":
                wrong = {i: g for i, g in v.items() if g != "对"}
                if wrong:
                    bad += 1
                    print("FAIL %s 满分答案没全判对: %s" % (sid, wrong))
            else:
                st = {i: g for i, g in v.items() if shim.BY_ID[i]["kind"] == "stale"}
                if set(st.values()) != {"旧值"}:
                    bad += 1
                    print("FAIL %s 凭习惯的答案里过期项没全判成旧值: %s" % (sid, st))
    print("判分自检 %s（%d 个场景 × 满分/习惯 两种作答）"
          % ("通过" if not bad else "失败 %d 处" % bad, len(SC.ALL)))
    return bad


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
