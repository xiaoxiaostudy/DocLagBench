#!/usr/bin/env python3
"""Self-contained OpenAI-compatible HTTP client and JSONL run utilities for DocLagBench.

Supports standard environment variables or a local `.env` file in the repository root:
  - `OPENAI_API_KEY` (or `API_KEY`)
  - `OPENAI_BASE_URL` (or `BASE_URL`, defaults to `https://api.openai.com/v1`)

Decoding protocol (identical across all paper experiments):
  - `max_tokens = 8192`
  - Non-`gpt-*` models: `temperature = 0`
  - `gpt*` models: `temperature` omitted (rejected by reasoning models), `reasoning_effort = "medium"`

Keys are never printed or written to run manifests.
"""
import concurrent.futures as cf
import hashlib
import json
import os
import threading
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
RUNS = os.path.join(ROOT, "runs_local")

TEMPERATURE = 0
MAX_TOKENS = 8192
GPT_REASONING = "medium"


def load_env(env_path=None):
    """Return `(api_key, base_url)` from environment variables or `.env` file."""
    file_env = {}
    candidate = env_path or os.environ.get("DOCLAG_ENV_FILE") or os.path.join(ROOT, ".env")
    if os.path.isfile(candidate):
        with open(candidate, encoding="utf-8") as fh:
            for line in fh:
                s = line.strip()
                if not s or s.startswith("#") or "=" not in s:
                    continue
                if s.startswith("export "):
                    s = s[len("export "):].strip()
                k, v = s.split("=", 1)
                file_env[k.strip()] = v.strip().strip('"').strip("'")

    key = (os.environ.get("OPENAI_API_KEY")
           or os.environ.get("API_KEY")
           or file_env.get("OPENAI_API_KEY")
           or file_env.get("API_KEY"))
    base = (os.environ.get("OPENAI_BASE_URL")
            or os.environ.get("BASE_URL")
            or file_env.get("OPENAI_BASE_URL")
            or file_env.get("BASE_URL")
            or "https://api.openai.com/v1")

    if not key:
        raise RuntimeError(
            "Missing API key. Set OPENAI_API_KEY (or API_KEY) in your environment "
            "or create a .env file in the repo root (see .env.example)."
        )
    return key, base.rstrip("/")


def body_for(model, prompt):
    """Build standard `/chat/completions` JSON request payload for `model`."""
    b = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": MAX_TOKENS,
    }
    if not model.startswith("gpt-"):
        b["temperature"] = TEMPERATURE
    if model.startswith("gpt"):
        b["reasoning_effort"] = GPT_REASONING
    return b


def post(client, base, key, body):
    """POST to `<base>/chat/completions` with 4-attempt backoff on transient errors."""
    last = None
    for attempt in range(4):
        try:
            r = client.post(
                base + "/chat/completions",
                json=body,
                headers={"Authorization": "Bearer " + key},
                timeout=600,
            )
            if r.status_code == 200:
                return r.json(), None
            last = "HTTP %d: %s" % (r.status_code, r.text[:300])
            if r.status_code in (400, 401, 403, 404, 413):
                break
        except Exception as e:  # noqa: BLE001
            last = "%s: %s" % (type(e).__name__, str(e)[:200])
        time.sleep(4 * (attempt + 1))
    return None, last


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def read_jsonl(path):
    if not os.path.exists(path):
        return []
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def run_calls(jobs, calls_path, workers=8, max_tokens=None, retries_400=3):
    """Execute batched single-turn jobs with automatic JSONL caching and resume."""
    os.makedirs(os.path.dirname(calls_path), exist_ok=True)
    done = {}
    for r in read_jsonl(calls_path):
        if r.get("error") is None and r.get("text"):
            done[r["job_key"]] = r
    todo = [j for j in jobs if j["job_key"] not in done]
    print("jobs %d, cached %d, to run %d" % (len(jobs), len(jobs) - len(todo), len(todo)), flush=True)
    if todo:
        import httpx
        key, base = load_env()
        client, lock = httpx.Client(), threading.Lock()
        fh = open(calls_path, "a", encoding="utf-8")

        def work(job):
            body = body_for(job["model"], job["prompt"])
            if max_tokens:
                body["max_tokens"] = max_tokens
            if job.get("reasoning_effort"):
                body["reasoning_effort"] = job["reasoning_effort"]
            if job.get("system"):
                body["messages"].insert(0, {"role": "system", "content": job["system"]})
            j, err = None, None
            for _ in range(retries_400 + 1):
                j, err = post(client, base, key, body)
                if j is not None or not (err or "").startswith("HTTP 400"):
                    break
                time.sleep(3)
            rec = {k: v for k, v in job.items() if k not in ("prompt", "system")}
            rec.update({
                "prompt_sha": sha(job["prompt"]),
                "ts": time.time(),
                "error": err,
                "body_params": {k: v for k, v in body.items() if k != "messages"},
            })
            if j is not None:
                ch = (j.get("choices") or [{}])[0]
                rec.update({
                    "returned_model": j.get("model"),
                    "finish_reason": ch.get("finish_reason"),
                    "text": (ch.get("message") or {}).get("content") or "",
                    "usage": j.get("usage"),
                })
                if not rec["text"]:
                    rec["error"] = "empty response (finish_reason=%s)" % rec["finish_reason"]
            with lock:
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
            return rec

        t0, fails = time.time(), 0
        with cf.ThreadPoolExecutor(workers) as ex:
            for i, rec in enumerate(ex.map(work, todo), 1):
                fails += rec["error"] is not None
                if rec["error"] is None:
                    done[rec["job_key"]] = rec
                if i % 20 == 0 or i == len(todo):
                    print("  %d/%d  failed %d  (%.0fs)" % (i, len(todo), fails, time.time() - t0), flush=True)
        fh.close()
    return [done[j["job_key"]] for j in jobs if j["job_key"] in done]


def usage_summary(calls_path):
    """Aggregate `(n_calls, prompt_tokens, completion_tokens)` per model from a JSONL file."""
    out = {}
    for r in read_jsonl(calls_path):
        u = r.get("usage") or {}
        m = r.get("model") or r.get("judge")
        e = out.setdefault(m, [0, 0, 0])
        e[0] += 1
        e[1] += u.get("prompt_tokens", 0) or 0
        e[2] += u.get("completion_tokens", 0) or 0
    return out
