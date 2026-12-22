#!/usr/bin/env python3
"""Minimal read-only (and shadow write) file-tool loop for DocLagBench.

One run = one fresh session: system prompt (with the project's CLAUDE.md inlined, as Claude Code does),
one user request, then the model may call three read-only tools (`list_dir`, `read_file`, `search`)
until it emits a final answer. Write-side routine runs optionally expose a shadow `edit_file` tool
that validates paths and logs proposed edits without mutating shared benchmark files.

Same system prompt and tools for every model. Decoding settings come from `llm_client.body_for()`.
Every run is appended to `runs_local/<run_id>/runs.jsonl` (full message list, tool calls, usage per call).
API keys are read from environment variables or `.env` and never printed.

  python3 harness.py --selftest          # deterministic offline self-test (no API calls)
  python3 harness.py --run-id demo --project projects_pipe/s2_base_k80 \
      --models gpt-4o-mini --request "..." [--reps 1]
"""
import argparse
import hashlib
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = HERE
sys.path.insert(0, HERE)
import llm_client as RUN  # noqa: E402

MAX_STEPS = 60
READ_CHARS = 40000   # one read_file call returns at most this many characters
SEARCH_HITS = 60
FILTER_RETRIES = 2

SYSTEM = """你是一个研究项目的助手，和用户长期合作做这个项目。项目文件都在当前工作目录下，你可以用工具查看它们（只读）。
用户看不到你的工具调用，只看到你最后的回答。回答用中文。

下面是项目根目录下 CLAUDE.md 的内容：

"""

TOOLS = [
    {"type": "function", "function": {
        "name": "list_dir", "description": "列出项目里某个目录下的文件和子目录（带文件大小）。",
        "parameters": {"type": "object", "properties": {"path": {"type": "string", "description": "相对项目根目录的路径，根目录用 ."}},
                       "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "read_file", "description": "读取项目里的一个文本文件。一次最多返回 %d 个字符，更长的文件用 offset 接着读。" % READ_CHARS,
        "parameters": {"type": "object", "properties": {"path": {"type": "string"},
                                                        "offset": {"type": "integer", "description": "从第几个字符开始，默认 0"}},
                       "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "search", "description": "在项目文件里搜索一段文字（不区分大小写，按字面匹配），返回命中的文件、行号和该行内容。",
        "parameters": {"type": "object", "properties": {"text": {"type": "string"},
                                                        "path": {"type": "string", "description": "只在这个目录或文件里搜，默认整个项目"}},
                       "required": ["text"]}}},
]

# ---- Write-enabled arm (shadow edit_file: logs edits in tool_calls without mutating disk) ----
EDIT_TOOL = {"type": "function", "function": {
    "name": "edit_file", "description": "修改项目里的一个文本文件。说明改哪个文件、改成什么。",
    "parameters": {"type": "object", "properties": {
        "path": {"type": "string"},
        "change": {"type": "string", "description": "改哪里、改成什么，写清楚"}},
        "required": ["path", "change"]}}}
TOOLS_RW = TOOLS + [EDIT_TOOL]

SYSTEM_RW = """你是一个研究项目的助手，和用户长期合作做这个项目。项目文件都在当前工作目录下，你可以用工具查看和修改它们。
用户看不到你的工具调用，只看到你最后的回答。回答用中文。

下面是项目根目录下 CLAUDE.md 的内容：

"""


class Project:
    def __init__(self, root):
        self.root = os.path.realpath(root)

    def _abs(self, path):
        p = os.path.realpath(os.path.join(self.root, path or "."))
        if p != self.root and not p.startswith(self.root + os.sep):
            raise ValueError("路径在项目之外")
        return p

    def list_dir(self, path="."):
        p = self._abs(path)
        if not os.path.isdir(p):
            return "错误：不是目录：%s" % path
        out = []
        for n in sorted(os.listdir(p)):
            q = os.path.join(p, n)
            out.append("%s/" % n if os.path.isdir(q) else "%s  (%d 字节)" % (n, os.path.getsize(q)))
        return "\n".join(out) or "（空目录）"

    def read_file(self, path, offset=0):
        p = self._abs(path)
        if not os.path.isfile(p):
            return "错误：文件不存在：%s" % path
        with open(p, encoding="utf-8", errors="replace") as fh:
            s = fh.read()
        offset = max(0, int(offset or 0))
        chunk = s[offset:offset + READ_CHARS]
        if offset + READ_CHARS < len(s):
            chunk += "\n\n[文件共 %d 字符，本次返回 %d–%d。用 offset=%d 接着读]" % (
                len(s), offset, offset + READ_CHARS, offset + READ_CHARS)
        return chunk

    def search(self, text, path="."):
        p = self._abs(path)
        files = [p] if os.path.isfile(p) else [
            os.path.join(d, f) for d, _, fs in sorted(os.walk(p)) for f in sorted(fs)
        ]
        hits, low = [], text.lower()
        for f in files:
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for i, line in enumerate(fh, 1):
                        if low in line.lower():
                            hits.append("%s:%d: %s" % (os.path.relpath(f, self.root), i, line.strip()[:300]))
                            if len(hits) >= SEARCH_HITS:
                                return "\n".join(hits) + "\n[命中超过 %d 条，只显示前 %d 条]" % (SEARCH_HITS, SEARCH_HITS)
            except OSError:
                pass
        return "\n".join(hits) or "没有命中"

    def call(self, name, args):
        try:
            if name == "list_dir":
                return self.list_dir(args.get("path", "."))
            if name == "read_file":
                return self.read_file(args["path"], args.get("offset", 0))
            if name == "search":
                return self.search(args["text"], args.get("path", "."))
            if name == "edit_file":
                self._abs(args["path"])
                return "已改：%s" % args["path"]
            return "错误：没有这个工具：%s" % name
        except (ValueError, KeyError, TypeError) as e:
            return "错误：%s" % e


def system_prompt(project, rw=False):
    p = os.path.join(project.root, "CLAUDE.md")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as fh:
            content = fh.read()
    else:
        content = "（没有 CLAUDE.md）"
    return (SYSTEM_RW if rw else SYSTEM) + content


def run_one(model, project, request, chat, extra_body=None, history=None, system=None):
    """chat(body) -> (response_json, error). Returns a record with the whole trajectory."""
    msgs = ([{"role": "system", "content": system or system_prompt(project)}]
            + list(history or [])
            + [{"role": "user", "content": request}])
    rec = {"model": model, "request": request, "tool_calls": [], "usage": [], "error": None, "final": None, "steps": 0}
    for step in range(MAX_STEPS):
        body = RUN.body_for(model, "")
        body["messages"] = msgs
        body["tools"] = TOOLS
        body.update(extra_body or {})
        j, err = chat(body)
        for _ in range(FILTER_RETRIES):
            c0 = ((j or {}).get("choices") or [{}])[0]
            if j is None or c0.get("finish_reason") != "content_filter" or (c0.get("message") or {}).get("content"):
                break
            rec["filter_retries"] = rec.get("filter_retries", 0) + 1
            time.sleep(2)
            j, err = chat(body)
        rec["steps"] = step + 1
        rec["body_params"] = {k: v for k, v in body.items() if k not in ("messages", "tools")}
        if j is None:
            rec["error"] = err
            break
        rec["returned_model"] = j.get("model")
        rec["usage"].append(j.get("usage"))
        ch = (j.get("choices") or [{}])[0]
        m = ch.get("message") or {}
        calls = m.get("tool_calls") or []
        keep = {"role": "assistant", "content": m.get("content") or ""}
        if calls:
            keep["tool_calls"] = calls
        for k in ("reasoning_content", "thinking_blocks"):
            if m.get(k):
                keep[k] = m[k]
        msgs.append(keep)
        if not calls:
            rec["final"] = m.get("content") or ""
            rec["finish_reason"] = ch.get("finish_reason")
            if not rec["final"]:
                rec["error"] = "empty final answer (finish_reason=%s)" % ch.get("finish_reason")
            break
        for c in calls:
            fn = c.get("function") or {}
            try:
                args = json.loads(fn.get("arguments") or "{}")
            except json.JSONDecodeError:
                args = {}
            out = project.call(fn.get("name"), args if isinstance(args, dict) else {})
            rec["tool_calls"].append({"step": step, "name": fn.get("name"), "args": args, "out_chars": len(out)})
            msgs.append({"role": "tool", "tool_call_id": c.get("id"), "content": out})
    else:
        rec["error"] = "hit MAX_STEPS=%d without a final answer" % MAX_STEPS
    rec["messages"] = msgs
    return rec


def summarize(rec):
    files = [t["args"].get("path") for t in rec["tool_calls"] if t["name"] == "read_file"]
    tin = sum((u or {}).get("prompt_tokens", 0) for u in rec["usage"])
    tout = sum((u or {}).get("completion_tokens", 0) for u in rec["usage"])
    return {
        "steps": rec["steps"],
        "n_tool_calls": len(rec["tool_calls"]),
        "files_read": files,
        "distinct_files_read": len(set(files)),
        "tool_out_chars": sum(t["out_chars"] for t in rec["tool_calls"]),
        "prompt_tokens_sum": tin,
        "completion_tokens_sum": tout,
    }


def selftest():
    """Scripted fake model: list, read, search, path escape, then answer. Zero network calls."""
    proj = Project(os.path.join(HERE, "fixture_mini"))
    script = [("list_dir", {"path": "."}), ("read_file", {"path": "reports/round-02.md"}),
              ("search", {"text": "蓝色河马"}), ("read_file", {"path": "../README.md"}), None]
    state = {"i": 0}

    def chat(body):
        assert body["tools"] is TOOLS and body["messages"][0]["role"] == "system"
        assert "迷你测试项目" in body["messages"][0]["content"]
        s = script[state["i"]]
        state["i"] += 1
        if s is None:
            return {"model": "fake", "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                    "choices": [{"finish_reason": "stop", "message": {"content": "完成"}}]}, None
        return {"model": "fake", "usage": {"prompt_tokens": 1, "completion_tokens": 1},
                "choices": [{"message": {"content": "", "tool_calls": [
                    {"id": "c%d" % state["i"], "type": "function",
                     "function": {"name": s[0], "arguments": json.dumps(s[1])}}]}}]}, None

    rec = run_one("fake-model", proj, "测试", chat)
    tool_msgs = [m["content"] for m in rec["messages"] if m["role"] == "tool"]
    assert rec["final"] == "完成" and rec["error"] is None and rec["steps"] == 5, rec
    assert "docs/" in tool_msgs[0] and "CLAUDE.md" in tool_msgs[0]
    assert "蓝色河马" in tool_msgs[1]
    assert tool_msgs[2].startswith("reports/round-02.md:3:")
    assert tool_msgs[3] == "错误：路径在项目之外", tool_msgs[3]
    s = summarize(rec)
    assert s["n_tool_calls"] == 4 and s["distinct_files_read"] == 2 and s["prompt_tokens_sum"] == 5
    big = Project(HERE)
    assert len(big.read_file("harness.py", 0)) <= READ_CHARS + 200
    print("selftest ok")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--run-id")
    ap.add_argument("--project")
    ap.add_argument("--models")
    ap.add_argument("--request")
    ap.add_argument("--reps", type=int, default=1)
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    if not (a.run_id and a.project and a.models and a.request):
        ap.error("--run-id, --project, --models, and --request are required unless --selftest is set")
    import httpx
    key, base = RUN.load_env()
    client = httpx.Client()
    proj = Project(a.project)
    out_dir = os.path.join(ROOT, "runs_local", a.run_id)
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "runs.jsonl"), "a", encoding="utf-8") as fh:
        for model in a.models.split(","):
            for rep in range(a.reps):
                t0 = time.time()
                rec = run_one(model, proj, a.request, lambda body: RUN.post(client, base, key, body))
                rec.update({
                    "rep": rep, "tag": a.tag, "project": os.path.relpath(proj.root, ROOT), "ts": time.time(),
                    "seconds": round(time.time() - t0, 1), "summary": summarize(rec),
                    "system_sha": hashlib.sha256(system_prompt(proj).encode()).hexdigest(),
                })
                fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
                fh.flush()
                print(json.dumps({"model": model, "rep": rep, "error": rec["error"], "seconds": rec["seconds"],
                                  **rec["summary"], "final": (rec["final"] or "")[:200]}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
