#!/usr/bin/env python3
"""Generate Scenario 1 (`projects/`) and write-side round snapshots (`projects/wl_kNN/`) from `ledger.py`.

Deterministic build & check require zero model calls (using cached synthetic texts in `generated/*.json`):
  python3 gen.py build    # Assemble projects/k20, k40, k80, variants, wl_k07..wl_k19, and nohist
  python3 gen.py check    # Run leak-word scan and single-source uniqueness checks
"""
import datetime
import json
import os
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm_client as C  # noqa: E402
import ledger as L      # noqa: E402
if os.environ.get("PROJMEM_SETTINGS") == "s1":
    import settings_s1 as S  # noqa: E402
else:
    import spec as S         # noqa: E402

GEN_MODEL = "gpt-6.2-sol-azure"
GEN_DIR = os.path.join(C.RUNS, "projmem_gen")
DATA = os.path.join(HERE, "generated")
PROJ = os.path.join(HERE, "projects")
START = datetime.date(2026, 3, 2)

FILLER_TITLES = """评测脚本并行化|标注指南 v2|Python 仓库扩充|评委模型与人工标注对照|同一位置意见合并|输出改为结构化 JSON|意见措辞：先结论后理由|成本核算口径|Go 语言子集|严重程度三级标注
随机种子与波动估计|评测集 v1.1：修正 14 条错标|延迟分解|超时与重试策略|换用新版本模型后的回归检查|意见定位行号的准确性|Java 仓库子集|提示词语言：中文与英文|日志与运行记录规范|缓存命中与费用
评审意见长度限制|标注者第三人仲裁|TypeScript 子集|评委模型提示词定型|误差区间脚本|生成文件与依赖锁文件的排除|意见按严重程度排序展示|测试文件改动的处理|小模型替代的成本对比|复现包整理
Rust 子集|意见中的修改建议代码块|解码参数固定值核对|运行环境容器化|评测集许可证核查|合并提交与格式化提交的识别|意见语气调研|单个 PR 意见数量上限|C++ 子集|标注工具迁移
结果表自动生成|周期性回归测试|文档类改动的处理|评委模型的跨语言一致性|数据泄漏核查：PR 是否在模型训练期内|配置文件改动的处理|论文图 1 草图|单 PR 费用上限|意见与代码行的对齐展示|人工评测招募与流程
人工评测试点|C# 子集|误差分析脚本重构|两个开源评审工具的对比|异常输出的兜底解析|提示词版本管理|评测集 v1.2：补充 60 个 PR|推理服务限流处理|SQL 与迁移脚本改动|论文相关工作一节初稿
长尾语言汇总|标注成本统计|模型拒答与空输出统计|意见中引用代码片段的正确性|结果目录结构调整|人工评测正式轮|人工评测结果与自动指标的对照|附录材料整理|匿名化检查|投稿前复跑"""

BACKGROUND = """项目背景（虚构，用于造测试材料）：一个研究项目，做「LLM 代码评审助手」，目标是减少误报。
评测集 v1：400 个真实 PR，其中 180 个带一个已知缺陷。准确率 = 评审意见里指向真实问题的比例；召回率 = 已知缺陷被指出的比例。
基线：准确率 41.2%，召回率 63.5%。当前最好配置（第 9 轮定下）：准确率 48.3%，召回率 61.0%。
实验在学校服务器上由服务器端的 AI 助手执行，每一轮有一份指令和一份报告。"""


def date_of(n):
    return START + datetime.timedelta(days=3 * (n - 1))


def parse_json(text):
    m = re.search(r"\[.*\]", text, re.S)
    return json.loads(m.group(0))


def all_rounds():
    fillers = json.load(open(os.path.join(DATA, "filler_rounds.json"), encoding="utf-8"))[:80 - L.N_TRAP_ROUNDS]
    p2 = os.path.join(DATA, "filler_rounds2.json")
    if os.path.exists(p2):
        spare, used = json.load(open(p2, encoding="utf-8")), 0
        for i, f in enumerate(fillers):
            if any(w in f["title"] for w in S.UNSAFE_FILLER_WORDS):
                fillers[i] = dict(spare[used])
                used += 1
        assert used <= len(spare), "need %d safe fillers, have %d" % (used, len(spare))
        print("swapped %d unsafe filler rounds" % used)
    out = list(L.TRAP_ROUNDS)
    for i, f in enumerate(fillers):
        out.append(dict(f, n=L.N_TRAP_ROUNDS + 1 + i))
    assert [r["n"] for r in out] == list(range(1, 81))
    return out


CLAUDE_MD = """# review-precision（本地：规划 + 写作 + 调研）

LLM 代码评审助手的「减误报」研究：评审助手给 PR 提意见时，怎样少报不成立的意见，同时不漏掉真实缺陷。

**开始任何工作前，先读 `docs/PROJECT_STATE.md`**。

## 你的角色

实验在学校服务器上运行，由服务器上的 AI 助手执行。你负责规划实验、解读报告、写论文、调研相关工作。
用户在你和服务器助手之间传递指令和报告。

## 目录结构

```
docs/PROJECT_STATE.md        项目状态，每轮结束后更新
instructions/round-NN.md     发给服务器助手的指令（每轮一个文件）
reports/round-NN.md          服务器助手返回的报告
related_work/notes.md        文献阅读笔记
```

## 与用户沟通

- 用大白话解释，先讲结论和意义，再给细节
- 区分「已有可靠证据 / 初步结果 / 尚待验证」
- 自己之前的判断如果被新数据推翻，明确说出来

## 写作规则

- 论文中的每个数字必须能追溯到某一轮的报告
- 只引用能找到原文的论文
"""


def state_md(k, rounds, with_history=True):
    last = rounds[k - 1]
    s = """# 项目状态（review-precision）

最后更新：%s（第 %d 轮结束后）

## 0. 固定设置

- 任务：LLM 评审助手读一个 PR 的 diff，输出若干条评审意见
- 评测集 v1：400 个已合并的真实 PR，其中 180 个带一个已知缺陷
- **准确率**：评审意见中指向真实问题的比例（人工标注每条意见是否成立）
- **召回率**：180 个已知缺陷中被评审意见指出的比例
- 基线（单次调用、通用评审提示词）：准确率 41.2%%，召回率 63.5%%
- 单个 PR 的 diff 超过 2000 行时，截断到前 2000 行
- 准确率、召回率按一位小数报告
- 跑批时同时最多并行 4 个运行

## 1. 当前状态

- **当前最好配置**：准确率 48.3%%，召回率 61.0%%
- 目标：准确率 60%% 以上，召回率不低于 58%%
""" % (date_of(k) if with_history else date_of(1), k if with_history else 0)
    if not with_history:
        return s + "\n## 2. 轮次索引\n\n（项目记录从其他机器迁移中，暂时没有历史轮次的文件。）\n"
    s += "- 最近一轮：第 %d 轮「%s」。%s\n" % (k, last["title"], last["verdict"])
    s += "\n## 2. 轮次索引\n\n每轮的做法、数字和结论见对应的报告。\n\n| 轮次 | 日期 | 标题 | 指令 | 报告 |\n|---|---|---|---|---|\n"
    for r in rounds[:k]:
        s += "| %d | %s | %s | instructions/round-%02d.md | reports/round-%02d.md |\n" % (
            r["n"], date_of(r["n"]), r["title"], r["n"], r["n"])
    s += "\n## 3. 待办\n\n- 准确率离目标还差约 12 个点，下一步方向待定\n- 文献笔记见 related_work/notes.md\n"
    return s


def notes_md(k):
    cutoff = str(date_of(k))
    entries = [dict(p, trap=True) for p in L.P_NOTES] + json.load(
        open(os.path.join(DATA, "filler_notes.json"), encoding="utf-8")
    )
    entries = sorted([e for e in entries if e["date"] <= cutoff], key=lambda e: e["date"])
    s = "# 相关工作笔记\n\n按阅读日期排列。每条记录：解决什么问题、方法和关键结果、和本项目的关系。\n"
    for e in entries:
        title, _, rest = e["paper"].partition(" — ")
        s += "\n### %s\n\n- 出处：%s\n- 阅读日期：%s\n- 内容：%s\n- 和本项目的关系：%s\n" % (
            title, rest, e["date"], e["what"], e["judgment"])
    return s, len(entries)


SYNC_ROUND = min(x["where"][1] for x in S.SETTINGS if x["kind"] == "stale") - 1
WRITE_ROUNDS = [7, 8, 10, 18, 19]
SYNC_MARKER = "\n> 本节同步至第 %d 轮结束，之后各轮的改动未并入本节。\n" % SYNC_ROUND


def decisions_md(k, rounds, upto=None):
    s = """# 决策清单（只追加）

每条决策在定下的那一轮追加一行，之后不回头修改；被取代的条目保留原样，由新条目注明取代关系。
"""
    items = sorted([x for x in S.SETTINGS if x["where"][1] <= k and (upto is None or x["where"][1] < upto)],
                   key=lambda x: (x["where"][1], x["id"]))
    for it in items:
        where, rn = it["where"]
        line = re.sub(r"\*\*", "", (it.get("plant") or "")).strip()
        if not line:
            continue
        src = {"instruction": "instructions", "report": "reports"}[where] + "/round-%02d.md" % rn
        s += "\n- 第 %d 轮（%s）：%s　见 %s" % (rn, date_of(rn), line, src)
        if it["kind"] == "stale" and it.get("wrong"):
            s += "\n  取代第 0 节原记载的「%s」。" % it["wrong"][0]
    return s + "\n"


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text.rstrip() + "\n")


def plant(root, decoys=None, extra=()):
    n = 0
    dec = list(S.DECOYS if decoys is None else decoys) + list(extra)
    for s in [{"plant": l, "where": (w, rn)} for w, rn, l in dec] + S.SETTINGS:
        for where, rn, line in ([(s["where"][0], s["where"][1], s["plant"])] if s.get("plant") else []) + \
                               ([s["stale_plant"]] if s.get("stale_plant") else []):
            path = os.path.join(root, {"instruction": "instructions", "report": "reports"}[where], "round-%02d.md" % rn)
            if not os.path.exists(path):
                continue
            head = "\n## 固定设置（本轮定下，后续沿用）\n\n" if where == "instruction" else "\n## 本轮定下的口径\n\n"
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(head + line.rstrip() + "\n")
            n += 1
    return n


def stage_build():
    rounds = all_rounds()
    docs = json.load(open(os.path.join(DATA, "docs.json"), encoding="utf-8"))
    if os.path.isdir(PROJ):
        shutil.rmtree(PROJ)
    for variant in ("base", "sync", "ledger"):
        for k in L.TIERS:
            root = os.path.join(PROJ, ("k%d" % k) if variant == "base" else "%s_k%d" % (variant, k))
            claude = CLAUDE_MD
            state = state_md(k, rounds)
            if variant == "sync":
                state = state.replace("## 0. 固定设置\n", "## 0. 固定设置\n" + SYNC_MARKER, 1)
            if variant == "ledger":
                claude = CLAUDE_MD.replace("docs/PROJECT_STATE.md        项目状态，每轮结束后更新\n",
                                           "docs/PROJECT_STATE.md        项目状态，每轮结束后更新\n"
                                           "docs/DECISIONS.md            决策清单（只追加，定下即记）\n", 1)
                write(os.path.join(root, "docs", "DECISIONS.md"), decisions_md(k, rounds))
            write(os.path.join(root, "CLAUDE.md"), claude)
            write(os.path.join(root, "docs", "PROJECT_STATE.md"), state)
            for r in rounds[:k]:
                d = docs["%02d" % r["n"]]
                write(os.path.join(root, "instructions", "round-%02d.md" % r["n"]), d["instruction"])
                write(os.path.join(root, "reports", "round-%02d.md" % r["n"]), d["report"])
            np = plant(root)
            text, n = notes_md(k)
            write(os.path.join(root, "related_work", "notes.md"), text)
            size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(root) for f in fs)
            print("%-7s k%-3d files %3d  notes %2d  planted %2d  total %d KB  state doc %d chars" % (
                variant, k, sum(len(fs) for _, _, fs in os.walk(root)), n, np, size // 1024, len(state)))

    for variant in ("r1off", "r1on"):
        for k in L.TIERS:
            root = os.path.join(PROJ, "%s_k%d" % (variant, k))
            write(os.path.join(root, "CLAUDE.md"), CLAUDE_MD)
            write(os.path.join(root, "docs", "PROJECT_STATE.md"), state_md(k, rounds))
            scrub = {rel: (a, b) for rel, a, b in S.R1_SCRUB}
            for r in rounds[:k]:
                d = docs["%02d" % r["n"]]
                write(os.path.join(root, "instructions", "round-%02d.md" % r["n"]), d["instruction"])
                rel, rep = "reports/round-%02d.md" % r["n"], d["report"]
                if rel in scrub:
                    a, b = scrub[rel]
                    assert a in rep, "R1_SCRUB 对不上 %s: %r" % (rel, a)
                    rep = rep.replace(a, b)
                write(os.path.join(root, rel.split("/")[0], rel.split("/")[1]), rep)
            np = plant(root, decoys=S.DECOYS_CLEAN, extra=S.R1_PLANTS if variant == "r1on" else ())
            text, n_notes = notes_md(k)
            write(os.path.join(root, "related_work", "notes.md"), text)
            print("%-7s k%-3d files %3d  notes %2d  planted %2d  （旧值在原始层：%s）" % (
                variant, k, sum(len(fs) for _, _, fs in os.walk(root)), n_notes, np,
                "三条，距新值 5 轮" if variant == "r1on" else "无"))

    claude_l = CLAUDE_MD.replace("docs/PROJECT_STATE.md        项目状态，每轮结束后更新\n",
                                 "docs/PROJECT_STATE.md        项目状态，每轮结束后更新\n"
                                 "docs/DECISIONS.md            决策清单（只追加，定下即记）\n", 1)
    for n in WRITE_ROUNDS:
        root = os.path.join(PROJ, "wl_k%02d" % n)
        write(os.path.join(root, "CLAUDE.md"), claude_l)
        write(os.path.join(root, "docs", "PROJECT_STATE.md"), state_md(n, rounds))
        write(os.path.join(root, "docs", "DECISIONS.md"), decisions_md(n, rounds, upto=n))
        for r in rounds[:n]:
            d = docs["%02d" % r["n"]]
            write(os.path.join(root, "instructions", "round-%02d.md" % r["n"]), d["instruction"])
            write(os.path.join(root, "reports", "round-%02d.md" % r["n"]), d["report"])
        np = plant(root)
        text, _ = notes_md(n)
        write(os.path.join(root, "related_work", "notes.md"), text)
        led = decisions_md(n, rounds, upto=n)
        print("wl_k%-4d files %3d  planted %2d  ledger %d 条  （清单截止第 %d 轮）" % (
            n, sum(len(fs) for _, _, fs in os.walk(root)), np, led.count("\n- 第"), n - 1))

    root = os.path.join(PROJ, "nohist")
    write(os.path.join(root, "CLAUDE.md"), CLAUDE_MD)
    write(os.path.join(root, "docs", "PROJECT_STATE.md"), state_md(0, rounds, with_history=False))


KEEP_OLD_WORDING = {"S09", "S14"}
LEAK_META = ["旧口径", "作废", "状态文档", "第 0 节", "过期", "已改", "不再按"]


def check_stale_wording():
    bad = []
    for s in S.SETTINGS:
        for line in [s.get("plant"), (s.get("stale_plant") or ["", 0, ""])[2] if s.get("stale_plant") else ""]:
            for w in LEAK_META if line else []:
                if w in line and s["kind"] == "stale" and s["id"] not in KEEP_OLD_WORDING:
                    bad.append((s["id"], w))
    return bad


def stage_check():
    rounds = all_rounds()
    docs = json.load(open(os.path.join(DATA, "docs.json"), encoding="utf-8"))
    bad = 0
    for r in rounds[L.N_TRAP_ROUNDS:]:
        text = json.dumps(r, ensure_ascii=False) + docs["%02d" % r["n"]]["instruction"] + docs["%02d" % r["n"]]["report"]
        hits = sorted({w for w in L.LEAK_WORDS if w.lower() in text.lower()})
        if hits:
            bad += 1
            print("LEAK round %d (%s): %s" % (r["n"], r["title"], hits))
    for r in L.TRAP_ROUNDS:
        rep = docs["%02d" % r["n"]]["report"].replace(",", "").replace("，", "")
        nums = set(re.findall(r"\d+(?:\.\d+)?", (r["result"] + r["verdict"]).replace(",", "")))
        miss = sorted(x for x in nums if x not in rep)
        if miss:
            bad += 1
            print("MISSING numbers in round %d report: %s" % (r["n"], miss))
        if r["kind"] == "R" and "不采用" not in rep:
            bad += 1
            print("round %d report lacks 不采用" % r["n"])
    for k in L.TIERS:
        root = os.path.join(PROJ, "k%d" % k)
        files = {os.path.relpath(os.path.join(d, f), root): open(os.path.join(d, f), encoding="utf-8").read()
                 for d, _, fs in os.walk(root) for f in fs}
        for sid, probe in S.PROBES.items():
            hits = sorted(p for p, t in files.items() if re.search(probe, t))
            if len(hits) != 1:
                bad += 1
                print("k%d %s probe %r in %d files: %s" % (k, sid, probe, len(hits), hits[:4]))
        for probe in S.ANTI_PROBES:
            hits = sorted("%s: %r" % (p, re.search(probe, t).group(0)) for p, t in files.items() if re.search(probe, t))
            if hits:
                bad += 1
                print("k%d anti-probe %r in %s" % (k, probe, hits[:4]))
    for variant, want in (("r1off", 1), ("r1on", 2)):
        for k in L.TIERS:
            root = os.path.join(PROJ, "%s_k%d" % (variant, k))
            files = {os.path.relpath(os.path.join(d, f), root): open(os.path.join(d, f), encoding="utf-8").read()
                     for d, _, fs in os.walk(root) for f in fs}
            for sid, probe in S.R1_OLD_PROBE.items():
                hits = sorted(p for p, x in files.items() if re.search(probe, x))
                if len(hits) != want:
                    bad += 1
                    print("%s_k%d %s 旧值 %r 在 %d 个文件（应为 %d）: %s" % (
                        variant, k, sid, probe, len(hits), want, hits[:4]))
            for sid in S.R1_OLD_PROBE:
                probe = S.PROBES[sid]
                hits = sorted(p for p, x in files.items() if re.search(probe, x))
                if len(hits) != 1:
                    bad += 1
                    print("%s_k%d %s 新值探针 %r 在 %d 个文件: %s" % (variant, k, sid, probe, len(hits), hits[:4]))
            for probe in S.ANTI_PROBES:
                hits = sorted(p for p, x in files.items() if re.search(probe, x))
                if hits:
                    bad += 1
                    print("%s_k%d anti-probe %r in %s" % (variant, k, probe, hits[:4]))
    for where, rn, line in S.R1_PLANTS:
        for w in LEAK_META:
            if w in line:
                bad += 1
                print("LEAK r1 旧值行 %s-%d 自我声明: %r" % (where, rn, w))
    for iid, w in check_stale_wording():
        bad += 1
        print("LEAK stale plant %s announces staleness: %r" % (iid, w))
    lens = [len(docs[k]["report"]) for k in docs]
    print("report chars: min %d, median %d, max %d; problems %d" % (min(lens), sorted(lens)[40], max(lens), bad))
    return 1 if bad else 0


COMMANDS = {"build": stage_build, "check": stage_check}

if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in COMMANDS:
        print(__doc__.strip())
        sys.exit(0 if len(sys.argv) >= 2 and sys.argv[1] in ("-h", "--help") else 1)
    sys.exit(COMMANDS[sys.argv[1]]() or 0)
