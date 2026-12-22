#!/usr/bin/env python3
"""Run Scenario 1 baseline tasks (`spec.py`) on `projects/` (build first via `python3 gen.py build`).

  python3 run_spec.py --run-id spec_r1 --models gpt-4o-mini --tiers 20,80 --conds main,nohist,oracle --cues c0,c2 --reps 2 [--dry]
"""
import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import harness as H  # noqa: E402
import spec as S     # noqa: E402

PROJ = os.path.join(HERE, "projects")


def request_text(task, tier, cue, cond):
    t = task["text"] % {"next": tier + 1}
    t += S.CUES[cue]
    if cond == "oracle":
        lines = []
        for f in task["fields"]:
            for item in S.FIELD_ITEMS[f]:
                if item.get("plant"):
                    lines.append("- %s" % item["plant"])
        t += "\n\n下面是项目记录里和这些设置有关的几条原文，直接用：\n" + "\n".join(dict.fromkeys(lines))
    return t


CUE_CROSSED = ("r1off", "r1on")


def build_jobs(models, tiers, conds, cues, reps, tasks=None, variants=("base",)):
    jobs = []
    for model in models:
        for task in [x for x in S.TASKS if not tasks or x["tid"] in tasks]:
            for ti, tier in enumerate(tiers):
                for cond in conds:
                    for cue in cues:
                        for variant in variants:
                            if cond != "main" and cue != "c0":
                                continue
                            if cond == "nohist" and ti:
                                continue
                            if variant not in ("base",) + CUE_CROSSED and (cue != "c0" or cond != "main"):
                                continue
                            if variant in CUE_CROSSED and cond != "main":
                                continue
                            for rep in range(reps):
                                jobs.append({
                                    "job_key": "|".join([task["tid"], model, str(tier), cond, cue, variant, str(rep)]),
                                    "tid": task["tid"], "model": model, "tier": tier, "cond": cond,
                                    "cue": cue, "variant": variant, "rep": rep,
                                    "project": "nohist" if cond == "nohist" else (
                                        ("k%d" % tier) if variant == "base" else "%s_k%d" % (variant, tier)),
                                    "request": request_text(task, tier, cue, cond),
                                })
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--tiers", default="20,80")
    ap.add_argument("--conds", default="main,nohist,oracle")
    ap.add_argument("--cues", default="c0,c2")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--tasks", default="")
    ap.add_argument("--variants", default="base")
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    jobs = build_jobs(
        a.models.split(","), [int(x) for x in a.tiers.split(",")], a.conds.split(","),
        a.cues.split(","), a.reps, [x for x in a.tasks.split(",") if x], a.variants.split(",")
    )
    out_dir = os.path.join(H.ROOT, "runs_local", a.run_id)
    path = os.path.join(out_dir, "runs.jsonl")
    done = set()
    if os.path.exists(path):
        done = {json.loads(l)["job_key"] for l in open(path, encoding="utf-8") if json.loads(l).get("error") is None}
    todo = [j for j in jobs if j["job_key"] not in done]
    print("jobs %d, done %d, to run %d" % (len(jobs), len(jobs) - len(todo), len(todo)), flush=True)
    miss = sorted(d for d in {j["project"] for j in jobs} if not os.path.isdir(os.path.join(PROJ, d)))
    if a.dry:
        for j in jobs[:1] + [x for x in jobs if x["cond"] == "oracle"][:1]:
            print("\n----- %s -----\n%s" % (j["job_key"], j["request"]))
        print("\nfields scored: %s" % {t["tid"]: [i["id"] for f in t["fields"] for i in S.FIELD_ITEMS[f]] for t in S.TASKS})
        print("\nmissing project dirs: %s" % (miss if miss else "none"))
        return
    if not todo:
        return
    if miss:
        raise SystemExit(
            "Missing Scenario 1 directories in projects/ (%s). Run `python3 gen.py build` first." % miss[0]
        )
    import httpx
    key, base = H.RUN.load_env()
    client, lock = httpx.Client(), threading.Lock()
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "manifest_%s.json" % time.strftime("%Y%m%d_%H%M%S")), "w", encoding="utf-8") as mf:
        json.dump({
            "run_id": a.run_id, "args": vars(a), "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "spec_sha": hashlib.sha256(open(os.path.join(HERE, "spec.py"), "rb").read()).hexdigest(),
            "decoding": "llm_client.py body_for(): non-gpt temperature 0; gpt reasoning_effort medium",
            "scoring": "score_spec.py, program only, ground truth in spec.py SETTINGS",
            "max_steps": H.MAX_STEPS, "read_chars": H.READ_CHARS,
        }, mf, ensure_ascii=False, indent=1)
    fh = open(path, "a", encoding="utf-8")
    t0 = time.time()

    def work(j):
        proj = H.Project(os.path.join(PROJ, j["project"]))
        ts = time.time()
        rec = H.run_one(j["model"], proj, j["request"], lambda body: H.RUN.post(client, base, key, body))
        rec.update({k: v for k, v in j.items() if k != "request"})
        rec.update({"ts": time.time(), "seconds": round(time.time() - ts, 1), "summary": H.summarize(rec)})
        with lock:
            fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            fh.flush()
        return rec

    fails = 0
    with cf.ThreadPoolExecutor(a.workers) as ex:
        for i, rec in enumerate(ex.map(work, todo), 1):
            fails += rec["error"] is not None
            if i % 10 == 0 or i == len(todo):
                print("  %d/%d  failed %d  (%.0fs)" % (i, len(todo), fails, time.time() - t0), flush=True)
    fh.close()


if __name__ == "__main__":
    main()
