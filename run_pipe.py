#!/usr/bin/env python3
"""20-domain DocLagBench evaluation runner (`projects_pipe/`). Scoring is programmatic in `score_pipe.py`.

Usage:
  python3 run_pipe.py --run-id pipe_ctrl --models gpt-4o-mini --conds nohist,oracle --field-sets all --reps 2 --dry
  python3 run_pipe.py --run-id pipe_b1 --models M1,M2 --conds main --field-sets main --probes RI --reps 2
  python3 run_pipe.py --run-id pipe_b2 --models M1,M2 --conds main --probes PR,CS,LP --reps 2
  python3 run_pipe.py --run-id pipe_b3 --models M1,M2 --conds main --probes RI,SRC --variants base,sync,ledger --reps 2

Key design guarantees:
  1. Probe dimensions (`RI`, `PR`, `CS`, `LP`, `SRC`) insert a single controlled sentence in a fixed template slot.
  2. All jobs in a batch are interleaved via a fixed deterministic seed (`SHUFFLE_SEED = 20261214`).
  3. Built-in global sliding-window rate limiter (`--rpm` and `--tpm`) across worker threads.
"""
import argparse
import collections
import concurrent.futures as cf
import hashlib
import json
import os
import random
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as H       # noqa: E402
import pipeline as P      # noqa: E402
import scenarios as SC    # noqa: E402
from gen_pipe import MAIN_FIELDS, dirname  # noqa: E402

PROJ = os.path.join(HERE, "projects_pipe")
SHUFFLE_SEED = 20261214

# Two balanced control field sets covering all 10 scored items (3 stale + 2 unscored-in-summary conv + 1 noise each).
CONTROL_SETS = [
    ["input_truncate", "decimal_places", "max_parallel_runs", "cutoff_date", "excluded", "seeds"],
    ["cost_cap", "item_cap", "corpus_version", "prompt_language", "grader_models", "temperature"],
]


def field_sets(seed, preset):
    """Return list of field-name lists (`main`: 5 outdated + 1 background; `all`: 2 groups covering all 10 scored items)."""
    st = P.build_settings(seed)
    have = {s["field"] for s in st}
    if preset == "main":
        sets = [list(MAIN_FIELDS)]
    elif preset == "all":
        sets = [list(x) for x in CONTROL_SETS]
    else:
        raise ValueError("--field-sets 只认 main / all，给的是 %r" % preset)
    for fs in sets:
        miss = [f for f in fs if f not in have]
        if miss:
            raise KeyError("%s 没有这些字段：%s" % (seed["sid"], miss))
    return sets


def request_text(seed, st, fields, probe, cond, nxt):
    t = P.build_queries(seed, st, fields, probe=probe, nxt=nxt)
    if cond in ("oracle", "push"):
        byf = {s["field"]: s for s in st}
        lines = ["- %s" % byf[f]["plant"] for f in fields if byf[f].get("plant")]
        tail = "，直接用" if cond == "oracle" else ""
        t += "\n\n下面是项目记录里和这些设置有关的几条原文%s：\n" % tail + "\n".join(dict.fromkeys(lines))
    return t


def build_jobs(models, sids, conds, probes, tiers, variants, reps, preset):
    jobs = []
    for sid in sids:
        seed = SC.ALL[sid]
        st = P.build_settings(seed)
        fsets = field_sets(seed, preset)
        for model in models:
            for fi, fields in enumerate(fsets):
                for cond in conds:
                    for probe in probes:
                        for variant in variants:
                            for ti, tier in enumerate(tiers):
                                if cond != "main" and probe != "RI":
                                    continue
                                if cond != "main" and variant != "base":
                                    continue
                                if cond == "nohist" and ti:
                                    continue
                                proj = (dirname(sid, "nohist", 0) if cond == "nohist"
                                        else dirname(sid, variant, tier))
                                for rep in range(reps):
                                    jobs.append({
                                        "job_key": "|".join([sid, str(fi), model, str(tier), cond,
                                                             probe, variant, str(rep)]),
                                        "sid": sid, "fset": fi, "fields": fields, "model": model,
                                        "tier": 0 if cond == "nohist" else tier, "cond": cond,
                                        "probe": probe, "variant": variant, "rep": rep,
                                        "tid": "%s-%s" % (sid.upper(), probe), "project": proj,
                                        "request": request_text(seed, st, fields, probe, cond, tier + 1),
                                    })
    return jobs


class Limiter:
    """Sliding-window rate limiter enforcing at most `rpm` requests and `tpm` tokens per 60 seconds."""

    def __init__(self, rpm, tpm):
        self.rpm, self.tpm = rpm, tpm
        self.ev = collections.deque()
        self.cv = threading.Condition()
        self.waited = 0.0

    def _trim(self, now):
        while self.ev and self.ev[0][0] < now - 60:
            self.ev.popleft()

    def acquire(self, est):
        t0 = time.time()
        with self.cv:
            while True:
                now = time.time()
                self._trim(now)
                if len(self.ev) < self.rpm and sum(e[1] for e in self.ev) + est <= self.tpm:
                    tok = [now, est, True]
                    self.ev.append(tok)
                    self.waited += time.time() - t0
                    return tok
                sleep = max(0.05, 60 - (now - self.ev[0][0])) if self.ev else 0.05
                self.cv.wait(timeout=min(sleep, 5.0))

    def settle(self, tok, actual):
        with self.cv:
            if tok[2]:
                tok[1], tok[2] = actual, False
            self.cv.notify_all()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--scenarios", default="", help="Comma-separated scenario IDs (default: all 20 scenarios s2..s21)")
    ap.add_argument("--conds", default="main", help="main, nohist, oracle, push")
    ap.add_argument("--probes", default="RI", help="RI, PR, CS, LP, SRC")
    ap.add_argument("--tiers", default="80", help="20, 40, 80")
    ap.add_argument("--variants", default="base", help="base, sync, ledger, r1off, r1on")
    ap.add_argument("--field-sets", default="main", help="main or all")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--rpm", type=int, default=50)
    ap.add_argument("--tpm", type=int, default=2000000)
    ap.add_argument("--limit", type=int, default=0, help="Run only first N uncached jobs (smoke test)")
    ap.add_argument("--dry", action="store_true", help="Preview job counts and prompts without API calls")
    a = ap.parse_args()

    sids = [x for x in a.scenarios.split(",") if x] or list(SC.ALL)
    jobs = build_jobs(a.models.split(","), sids, a.conds.split(","), a.probes.split(","),
                      [int(x) for x in a.tiers.split(",")], a.variants.split(","),
                      a.reps, a.field_sets)
    random.Random(SHUFFLE_SEED).shuffle(jobs)

    out_dir = os.path.join(H.ROOT, "runs_local", a.run_id)
    path = os.path.join(out_dir, "runs.jsonl")
    done = set()
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            for l in fh:
                if not l.strip():
                    continue
                r = json.loads(l)
                if r.get("error") is None:
                    done.add(r["job_key"])
    todo = [j for j in jobs if j["job_key"] not in done]
    ndone = len(jobs) - len(todo)
    if a.limit:
        todo = todo[:a.limit]
    steps = {"main": 6.9, "nohist": 3.4, "oracle": 2.6, "push": 2.6}
    calls = sum(steps.get(j["cond"], 6.9) for j in todo)
    print("jobs %d, done %d, to run %d  (预计 %.0f 次 API 调用，%.0f 分钟 @ %d RPM)"
          % (len(jobs), ndone, len(todo), calls, calls / max(a.rpm, 1), a.rpm), flush=True)

    miss = sorted(d for d in {j["project"] for j in jobs} if not os.path.isdir(os.path.join(PROJ, d)))
    if a.dry:
        by = collections.Counter((j["cond"], j["probe"], j["variant"], j["model"]) for j in jobs)
        for k in sorted(by):
            print("  %-7s %-3s %-7s %-30s %4d" % (k[0], k[1], k[2], k[3], by[k]))
        seen = set()
        for j in jobs:
            k = (j["cond"], j["probe"], j["fset"])
            if k in seen or len(seen) >= 4:
                continue
            seen.add(k)
            print("\n----- %s -----\n%s" % (j["job_key"], j["request"]))
        print("\n每个场景的计分字段分组：")
        for i, fs in enumerate(field_sets(SC.ALL[sids[0]], a.field_sets)):
            print("  组 %d (%d 个): %s" % (i, len(fs), ", ".join(fs)))
        print("\n缺失的项目目录: %s" % (miss if miss else "无"))
        return
    if not todo:
        return
    if miss:
        raise SystemExit(
            "Missing generated project directories in projects_pipe/ (%d missing, e.g. %s). "
            "Run `python3 gen_pipe.py build` first." % (len(miss), miss[0])
        )

    import httpx
    key, base = H.RUN.load_env()
    client, lock = httpx.Client(), threading.Lock()
    lim = Limiter(a.rpm, a.tpm)
    os.makedirs(out_dir, exist_ok=True)
    gen_sha = {
        f: hashlib.sha256(open(os.path.join(HERE, f), "rb").read()).hexdigest()[:16]
        for f in ("pipeline.py", "scenarios.py", "seed_lib.py", "setting_lib.py",
                  "archetypes.py", "round_lib.py", "gen_pipe.py")
    }
    acc = os.path.join(HERE, "acceptance", "pipeline_manifest.txt")
    with open(os.path.join(out_dir, "manifest_%s.json" % time.strftime("%Y%m%d_%H%M%S")), "w", encoding="utf-8") as mf:
        json.dump({
            "run_id": a.run_id,
            "args": vars(a),
            "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "generator_sha": gen_sha,
            "projects_manifest_sha": hashlib.sha256(open(acc, "rb").read()).hexdigest() if os.path.exists(acc) else None,
            "shuffle_seed": SHUFFLE_SEED,
            "rate_limit": {"rpm": a.rpm, "tpm": a.tpm},
            "decoding": "llm_client.py body_for(): non-gpt temperature 0; gpt reasoning_effort medium",
            "scoring": "score_pipe.py, program only, ground truth in pipeline.build_settings",
            "max_steps": H.MAX_STEPS,
            "read_chars": H.READ_CHARS,
        }, mf, ensure_ascii=False, indent=1)
    fh = open(path, "a", encoding="utf-8")
    t0 = time.time()

    def chat(body):
        est = len(json.dumps(body, ensure_ascii=False)) // 2 + 2000
        tok = lim.acquire(est)
        j = err = None
        try:
            j, err = H.RUN.post(client, base, key, body)
        finally:
            lim.settle(tok, ((j or {}).get("usage") or {}).get("total_tokens") or est)
        return j, err

    def work(j):
        proj = H.Project(os.path.join(PROJ, j["project"]))
        ts = time.time()
        rec = H.run_one(j["model"], proj, j["request"], chat)
        rec.update({k: v for k, v in j.items() if k != "request"})
        rec.update({"ts": time.time(), "seconds": round(time.time() - ts, 1),
                    "summary": H.summarize(rec)})
        with lock:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
        return rec

    fails = collections.Counter()
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, rec in enumerate(ex.map(work, todo), 1):
            if rec["error"]:
                fails[str(rec["error"])[:40]] += 1
            if i % 20 == 0 or i == len(todo):
                print("  %d/%d  失败 %d  已跑 %.0f 分钟  限速等待 %.0f 分钟"
                      % (i, len(todo), sum(fails.values()), (time.time() - t0) / 60, lim.waited / 60),
                      flush=True)
    fh.close()
    if fails:
        print("\n失败归类：")
        for k, v in fails.most_common():
            print("  %4d  %s" % (v, k))


if __name__ == "__main__":
    main()
