#!/usr/bin/env python3
"""Run the write-side self-maintenance suite (`write_spec.py`). Scoring is in `write_score.py`.

Build Scenario 1 write-side workspaces (`projects/wl_k07..wl_k19`) first via `python3 gen.py build`.

  python3 write_run.py --run-id write_r1 --models gpt-4o-mini --reps 2 [--rounds 7,18] [--dry]
  python3 write_run.py --run-id write_r3 --models gpt-4o-mini --arms doc,nodoc,work --reps 2 [--dry]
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
import harness as H     # noqa: E402
import write_spec as W  # noqa: E402

PROJ = os.path.join(HERE, "projects")
SHUFFLE_SEED = 20261215


def build_jobs(models, reps, rounds=None, bare=False, arms=None):
    arms = arms or (["doc"] if bare else ["r1"])
    jobs = []
    for model in models:
        for task in [t for t in W.TASKS if not rounds or t["n"] in rounds]:
            for arm in arms:
                mk = W.request_text if arm == "r1" else W.ARMS[arm]
                for rep in range(reps):
                    jobs.append({
                        "job_key": "|".join(["r%02d" % task["n"], model, arm, str(rep)]),
                        "round": task["n"], "model": model, "rep": rep, "arm": arm,
                        "project": W.project_of(task), "bare": bare,
                        "rw": arm in W.RW_ARMS, "request": mk(task),
                    })
    random.Random(SHUFFLE_SEED).shuffle(jobs)
    return jobs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--models", required=True)
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument("--rounds", default="")
    ap.add_argument("--bare", action="store_true")
    ap.add_argument("--arms", default="", help="Comma-separated arms: %s" % ",".join(W.ARMS))
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    jobs = build_jobs(
        a.models.split(","), a.reps, [int(x) for x in a.rounds.split(",") if x], a.bare,
        [x for x in a.arms.split(",") if x] or None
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
        seen = set()
        for j in jobs:
            if j["arm"] in seen:
                continue
            seen.add(j["arm"])
            print("\n----- %s  (project %s, 工具 %s) -----\n%s"
                  % (j["job_key"], j["project"], "可写 4 把" if j["rw"] else "只读 3 把", j["request"]))
        print("\n每档作业数: %s" % dict(collections.Counter(x["arm"] for x in jobs)))
        print("\nscored per round: %s" % {t["n"]: [(f, "该取代" if st else "不该取代")
                                                   for f, _, st in W.items_of(t)] for t in W.TASKS})
        print("\n缺失的项目目录: %s" % (miss if miss else "无"))
        return
    if not todo:
        return
    if miss:
        raise SystemExit(
            "Missing write-side project snapshots in projects/ (%s). Run `python3 gen.py build` first." % miss[0]
        )
    import httpx
    key, base = H.RUN.load_env()
    client, lock = httpx.Client(), threading.Lock()
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "manifest_%s.json" % time.strftime("%Y%m%d_%H%M%S")), "w", encoding="utf-8") as mf:
        json.dump({
            "run_id": a.run_id, "args": vars(a), "started": time.strftime("%Y-%m-%d %H:%M:%S"),
            "write_spec_sha": hashlib.sha256(open(os.path.join(HERE, "write_spec.py"), "rb").read()).hexdigest(),
            "decoding": "llm_client.py body_for(): non-gpt temperature 0; gpt reasoning_effort medium",
            "scoring": "write_score.py, program only, ground truth in write_spec.py SUP",
            "max_steps": H.MAX_STEPS, "read_chars": H.READ_CHARS,
        }, mf, ensure_ascii=False, indent=1)
    fh = open(path, "a", encoding="utf-8")
    t0 = time.time()

    def work(j):
        proj = H.Project(os.path.join(PROJ, j["project"]))
        ts = time.time()
        rec = H.run_one(
            j["model"], proj, j["request"], lambda body: H.RUN.post(client, base, key, body),
            extra_body={"tools": H.TOOLS_RW} if j["rw"] else None,
            system=H.system_prompt(proj, rw=True) if j["rw"] else None,
        )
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
