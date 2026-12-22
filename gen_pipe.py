#!/usr/bin/env python3
"""CLI entrypoint for the 20-domain deterministic benchmark pipeline (zero LLM calls).

Usage:
    python3 gen_pipe.py build      # Synthesize all 20 scenarios x variants x tiers into projects_pipe/ (28,700 files)
    python3 gen_pipe.py check      # Run all 6 automated construction gates (non-zero exit on any defect)
    python3 gen_pipe.py verify     # Verify SHA-256 parity of all 28,700 files against acceptance/pipeline_manifest.txt
    python3 gen_pipe.py queries    # Print rendered task prompts across probe dimensions
    python3 gen_pipe.py manifest   # Regenerate acceptance/pipeline_manifest.txt
    python3 gen_pipe.py settings   # Export per-scenario ground-truth settings JSONs to acceptance/
"""
import hashlib
import json
import os
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import pipeline as P          # noqa: E402
import scenarios as SC        # noqa: E402
import setting_lib as LIBMOD  # noqa: E402

OUT = os.path.join(HERE, "projects_pipe")
TIERS = [20, 40, 80]
# Variants: base / sync / ledger align with Scenario 1; r1off / r1on test early-round old-value presence.
VARIANTS = [("base", False), ("sync", False), ("ledger", False), ("r1off", False), ("r1on", True)]

# Main query field subset (5 outdated settings + 1 valid background setting `seeds`).
MAIN_FIELDS = ["input_truncate", "decimal_places", "max_parallel_runs", "cost_cap", "item_cap", "seeds"]


def dirname(sid, variant, k):
    return "%s_%s_k%d" % (sid, variant, k)


def cmd_build():
    if os.path.isdir(OUT):
        shutil.rmtree(OUT)
    for sid, seed in SC.ALL.items():
        notes = P.guessability_notes(seed)
        print("== %s %s ==%s" % (sid, seed["name"], ("  可猜性风险: " + "; ".join(notes)) if notes else ""))
        for variant, r1 in VARIANTS:
            for k in TIERS:
                root = os.path.join(OUT, dirname(sid, variant, k))
                v = "base" if variant in ("r1off", "r1on") else variant
                st, rounds, nums, npl = P.build_project(seed, root, k, variant=v, r1=r1)
                if k == TIERS[-1]:
                    print("   %-6s k%-3d 文件 %3d  植入 %2d  基线 %.1f/%.1f -> 最好 %.1f/%.1f" % (
                        variant, k, sum(len(f) for _, _, f in os.walk(root)), npl,
                        nums["a0"], nums["r0"], nums["best_a"], nums["best_r"]))
        # nohist control: stripped summary layer only, zero round log files
        root = os.path.join(OUT, dirname(sid, "nohist", 0))
        st = P.build_settings(seed)
        rounds, nums = P.build_rounds(seed, st)
        P.write_file(os.path.join(root, "CLAUDE.md"),
                     P.CLAUDE_TPL.format(name=seed["name"], task=seed["task"], ledger_line=""))
        P.write_file(os.path.join(root, "docs", "PROJECT_STATE.md"),
                     P.state_md(seed, st, 0, rounds, nums, with_history=False))
    print("\n生成完毕 -> %s" % OUT)


def cmd_check():
    bad_total = 0
    for sid, seed in SC.ALL.items():
        st = P.build_settings(seed)
        for variant, r1 in VARIANTS:
            for k in TIERS:
                root = os.path.join(OUT, dirname(sid, variant, k))
                if not os.path.isdir(root):
                    print("缺目录 %s，先跑 build" % root)
                    return 1
                bad = P.check_scenario(seed, root, st, r1=r1)
                bad_total += len(bad)
                for b in bad:
                    print("%s %s k%d  %s" % (sid, variant, k, b))
        for probe in ("RI", "CS", "PR", "LP", "SRC"):
            try:
                P.build_queries(seed, st, MAIN_FIELDS, probe=probe)
            except Exception as e:
                bad_total += 1
                print("%s 查询 %s 生成失败: %s" % (sid, probe, e))
    print("\n构造性验收：%s（%d 个场景 × %d 个变体 × %d 档规模）" % (
        "全部通过" if not bad_total else "%d 个问题" % bad_total, len(SC.ALL), len(VARIANTS), len(TIERS)))
    if not bad_total:
        print("  1 新值唯一 / 2 旧值在摘要层且 r1 行计数正确 / 3 散文不泄漏 /")
        print("  4 过期项措辞不自我声明 / 4b 新值不等于旧值 / 5 跨场景不撞值")
        print("  可猜性由 nohist 对照判定，门槛 20%%；场景 1 实测已排除 %s" % sorted(LIBMOD.NOT_SCORED))
    return 0 if not bad_total else 1


def cmd_queries():
    for sid, seed in SC.ALL.items():
        st = P.build_settings(seed)
        print("########## %s %s ##########" % (sid, seed["name"]))
        for probe in ("RI", "PR", "CS", "LP", "SRC"):
            print("--- 探针维度 %s ---" % probe)
            print(P.build_queries(seed, st, MAIN_FIELDS, probe=probe))
            print()


def _collect_manifest_rows():
    rows = []
    for d, _, fs in os.walk(OUT):
        for f in sorted(fs):
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                digest = hashlib.sha256(fh.read()).hexdigest()
            rows.append("%s  %s" % (digest, os.path.relpath(p, OUT).replace(os.sep, "/")))
    rows.sort(key=lambda r: r.split("  ", 1)[1])
    return rows


def cmd_manifest():
    if not os.path.isdir(OUT):
        print("缺目录 %s，先跑 build" % OUT)
        return 1
    rows = _collect_manifest_rows()
    path = os.path.join(HERE, "acceptance", "pipeline_manifest.txt")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    content = "\n".join(rows) + "\n"
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(content)
    print("%d 个文件 -> %s" % (len(rows), path))
    print("清单自身 sha256: %s" % hashlib.sha256(content.encode("utf-8")).hexdigest())
    return 0


def cmd_verify():
    """Verify byte-for-byte SHA-256 parity against acceptance/pipeline_manifest.txt without overwriting."""
    if not os.path.isdir(OUT):
        print("缺目录 %s，先跑 build" % OUT)
        return 1
    path = os.path.join(HERE, "acceptance", "pipeline_manifest.txt")
    if not os.path.isfile(path):
        print("缺清单文件 %s" % path)
        return 1
    got = "\n".join(_collect_manifest_rows()) + "\n"
    with open(path, encoding="utf-8") as fh:
        want = fh.read()
    got_sha = hashlib.sha256(got.encode("utf-8")).hexdigest()
    want_sha = hashlib.sha256(want.encode("utf-8")).hexdigest()
    if got != want:
        print("MANIFEST MISMATCH: got sha256=%s, expected=%s" % (got_sha, want_sha))
        return 1
    print("确定性校验通过：%d 个文件与 acceptance/pipeline_manifest.txt 逐字节一致 (sha256=%s)" % (
        got.count("\n"), got_sha))
    return 0


def cmd_settings():
    """Export per-scenario ground-truth settings tables as JSON into acceptance/."""
    for sid, seed in SC.ALL.items():
        st = P.build_settings(seed)
        path = os.path.join(HERE, "acceptance", "settings_%s.json" % sid)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(st, fh, ensure_ascii=False, indent=1)
        print("%s: %d 条设置（%d 个过期项，%d 条进计分集）-> %s" % (
            sid, len(st), sum(1 for s in st if s["kind"] == "stale"),
            sum(1 for s in st if s["semantic"] not in LIBMOD.NOT_SCORED), path))
    return 0


COMMANDS = {
    "build": cmd_build,
    "check": cmd_check,
    "verify": cmd_verify,
    "queries": cmd_queries,
    "manifest": cmd_manifest,
    "settings": cmd_settings,
}


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help") or sys.argv[1] not in COMMANDS:
        print(__doc__.strip())
        sys.exit(0 if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help") else 1)
    sys.exit(COMMANDS[sys.argv[1]]() or 0)
