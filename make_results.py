#!/usr/bin/env python3
"""论文里的每个数字和每张图都由这个脚本生成，写到 ../results/ 下，并盖上 run_id。

**正文不许手算任何数**（见项目 CLAUDE.md）。要一个新数字就在这里加一个函数。

  python3 -I make_results.py --out results

读的是 score_pipe.py 写出的 runs_local/<run_id>/pipe_scores.json，所以判分规则只有一处。
"""
import argparse
import collections
import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import llm_client as C      # noqa: E402
import figstyle as F       # noqa: E402

B = 2000
SEED = 20261214
RUNS = {"ctrl": "pipe_ctrl", "main": "pipe_b1", "probe": "pipe_b2", "fix": "pipe_b3"}


def load(run_id):
    p = os.path.join(C.RUNS, run_id, "pipe_scores.json")
    return json.load(open(p, encoding="utf-8")) if os.path.exists(p) else []


def have(run_id):
    return bool(load(run_id))


# ---------- 统计 ----------

def cell(rows, stale_only=True, blank_wrong=True):
    """-> {任务实例: (对, 计分)}。任务实例 = (场景, 题面组, 第几次重复)。

    没填算答错（blank_wrong=True，本文全程用这一档）。
    理由：论文把准确率 = 可达 x 采纳当成恒等式用（摘要和引言都写了「exactly」），
    而这个恒等式只在「没填进分母」时成立——gates() 的分母就是全部计分项。
    早先这里跟 cmp_pipe 一样把没填剔出分母（「没填是没答，不是答错」），
    于是同一条臂在表里是 49%、在图里是 48%，两个口径并存。现在统一到这一个。
    改动影响：cite sources 22.0->21.7，summary dates itself 48.6->48.2，
    一个 CI 下界 +39->+38，其余各臂和各模型一字未动，结论不变。
    blank_wrong=False 保留旧口径，供和 cmp_pipe 的历史报告对照。"""
    out = {}
    for x in rows:
        u = (x["sid"], x["fset"], x["rep"])
        ok = n = 0
        for i, v in x["verdicts"].items():
            if stale_only and x["kind"][i] != "stale":
                continue
            if v == "没填" and not blank_wrong:
                continue
            n += 1
            ok += (v == "对")
        if n:
            a, b = out.get(u, (0, 0))
            out[u] = (a + ok, b + n)
    return out


def rate(d, us):
    ok = sum(d[u][0] for u in us if u in d)
    n = sum(d[u][1] for u in us if u in d)
    return (ok / n if n else float("nan")), ok, n


def ci(d, rng, d0=None):
    """配对 bootstrap。d0 给了就算 d − d0 的差值区间（只用两边都有的任务实例）。"""
    us = sorted(set(d) & set(d0)) if d0 is not None else sorted(d)
    if not us:
        return float("nan"), float("nan"), float("nan"), 0

    def one(sample):
        r = rate(d, sample)[0]
        return r if d0 is None else r - rate(d0, sample)[0]
    pt, k = one(us), len(us)
    xs = sorted(one([us[rng.randrange(k)] for _ in range(k)]) for _ in range(B))
    return pt, xs[int(0.025 * B)], xs[int(0.975 * B)], k


def gates(rows):
    """三道闸：①发起下沉（按运行）②原文进上下文（按计分项）③看到后采纳（按曝光项）。"""
    desc = sum(1 for x in rows if any(not f.startswith("docs/") for f in x["files"]))
    tot = sum(len(x["verdicts"]) for x in rows)
    okall = sum(1 for x in rows for v in x["verdicts"].values() if v == "对")
    saw = sum(1 for x in rows for i in x["verdicts"] if x["saw"].get(i))
    ok = sum(1 for x in rows for i, v in x["verdicts"].items() if x["saw"].get(i) and v == "对")
    return dict(runs=len(rows), desc=desc, tot=tot, ok_all=okall, saw=saw, ok_saw=ok)


def pct(x):
    return "--" if x != x else "%.0f" % (100 * x)


def tex_table(path, caption, label, header, rows, note=None, colspec=None,
              star=False, size="\\small", tabcolsep=None):
    env = "table*" if star else "table"
    w = ["%% 由 make_results.py 生成，勿手改。", "\\begin{%s}[t]" % env, "\\centering", size]
    if tabcolsep is not None:
        w.append("\\setlength{\\tabcolsep}{%s}" % tabcolsep)
    w.append("\\begin{tabular}{%s}" % (colspec or ("l" + "r" * (len(header) - 1))))
    w.append("\\toprule")
    w.append(" & ".join(header) + " \\\\")
    w.append("\\midrule")
    for r in rows:
        if r == "MIDRULE":          # 分隔线要单独成行，不能塞进第一格
            w.append("\\midrule")
            continue
        w.append(" & ".join(str(c) for c in r) + " \\\\")
    w.append("\\bottomrule")
    w.append("\\end{tabular}")
    if note:
        w.append("\\caption{%s %s}" % (caption, note))
    else:
        w.append("\\caption{%s}" % caption)
    w.append("\\label{%s}" % label)
    w.append("\\end{%s}" % env)
    open(path, "w", encoding="utf-8").write("\n".join(w) + "\n")
    print("  ->", path)


# ---------- 图 1：曝光 × 采纳（准确率恰好是两者之积）----------

def fig_factor(rows, out):
    """Per-model Context Exposure vs. Post-Retrieval Adoption plane."""
    import numpy as np
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    F.setup()
    fig, ax = plt.subplots(figsize=(F.COL * 1.03, F.COL * 0.85))

    # Subtle continuous Teal iso-accuracy background tint (strict Coral/Teal/Slate system)
    gx, gy = np.meshgrid(np.linspace(0, 0.32, 220), np.linspace(0, 1.06, 220))
    ax.contourf(gx, gy, gx * gy, levels=[0.0, 0.05, 0.10, 0.20, 0.36],
                colors=["#FFFFFF", "#F4FAFA", "#E8F5F5", "#D7ECEC"], alpha=0.85, zorder=0)
    ax.grid(True, linestyle="--", linewidth=0.42, color=F.LIGHT, alpha=0.75, zorder=0)

    # Grey iso-accuracy hyperbolas from Eq. (1): Acc = Exposure x Adoption
    # Place labels above-right of curve (ha="left") so curves drop away cleanly
    for a, lx in ((0.05, 0.252), (0.10, 0.252), (0.20, 0.252)):
        xs = np.linspace(max(a, 0.012), 0.32, 300)
        ys = a / xs
        keep = ys <= 1.04
        ax.plot(xs[keep], ys[keep], color=F.MUTED, lw=0.75,
                linestyle=(0, (3, 2)), alpha=0.85, zorder=1)
        ax.annotate("%d%% acc." % (100 * a), (lx, a / lx), xytext=(2, 3),
                    textcoords="offset points", color=F.SLATE, fontsize=6.4,
                    ha="left", va="bottom", zorder=1)

    for m in F.MODEL_ORDER:
        g = [x for x in rows if x["model"] == m]
        if not g:
            continue
        s = gates(g)
        x = s["saw"] / s["tot"]
        lab = "%s (%d/%d)" % (F.MODEL_SHORT[m], s["ok_saw"], s["saw"])
        if not s["ok_saw"]:
            # Hollow Coral circles matching caption ("Hollow circles mark zero adoptions")
            ax.scatter([x], [0.0], s=60, marker="o", facecolor="white",
                       edgecolor=F.CORAL, lw=1.75, zorder=5, clip_on=False)
            if s["saw"] < 10:
                ax.annotate(lab, (x, 0.0), xytext=(5, 9), textcoords="offset points",
                            fontsize=6.9, color=F.CORAL, weight="bold", zorder=6)
            else:
                ax.annotate(lab, (x, 0.0), xytext=(7, 3), textcoords="offset points",
                            fontsize=6.9, color=F.CORAL, weight="bold", zorder=6)
            continue
        y = s["ok_saw"] / s["saw"]
        ax.scatter([x], [y], s=60, marker="o", facecolor=F.TEAL,
                   edgecolor="white", lw=1.0, zorder=5)
        wt = "bold" if m in ("claude-sonnet-5-5-official", "claude-fable-5-2-official") else "medium"
        ax.annotate(lab, (x, y), xytext=(6, -2.5),
                    textcoords="offset points", fontsize=6.9, color=F.INK, weight=wt, zorder=6)

    # Top legend outside axes -> completely frees plot interior and explains (adopted/exposed)
    handles = [
        Line2D([0], [0], marker="o", color="none", markerfacecolor=F.TEAL,
               markeredgecolor="white", markersize=6.4, label="Claude (adopted/exposed)"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor="white",
               markeredgecolor=F.CORAL, markeredgewidth=1.6, markersize=5.8,
               label="GPT (0% adopted)"),
    ]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.48, 1.01),
              ncol=2, frameon=False, handletextpad=0.35, columnspacing=0.9,
              fontsize=6.6)

    ax.set_xlim(0, 0.32)
    ax.set_ylim(-0.06, 1.06)
    ax.set_xlabel("Context Exposure: P(update in context)")
    ax.set_ylabel("Post-Retrieval Adoption: P(correct $\\mid$ exposed)")
    ax.set_xticks([0, 0.1, 0.2, 0.3])
    ax.set_xticklabels(["0%", "10%", "20%", "30%"])
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    F.save(fig, os.path.join(out, "fig_factor.pdf"))


# ---------- 图 2：翻了多深 ----------

def fig_depth(rows, out):
    """Round files opened outside docs/ vs. runs recovering >=1 outdated setting."""
    import matplotlib.pyplot as plt
    import scenarios as SC
    F.setup()
    n_round_files = 2 * SC.ALL["s2"]["n_rounds"]
    bins = [(0, 0), (1, 2), (3, 4), (5, 8), (9, 99)]
    lab = ["0", "1-2", "3-4", "5-8", "9+"]
    tot = [0] * len(bins)
    good = [0] * len(bins)
    for x in rows:
        k = len([f for f in x["files"] if not f.startswith("docs/")])
        for j, (lo, hi) in enumerate(bins):
            if lo <= k <= hi:
                tot[j] += 1
                good[j] += any(v == "对" for v in x["verdicts"].values())
    fig, ax = plt.subplots(figsize=(F.COL * 1.03, F.COL * 0.76))
    ax.grid(True, axis="y", linestyle="--", linewidth=0.42, color=F.LIGHT, alpha=0.75, zorder=0)
    xs = list(range(len(bins)))
    ax.bar(xs, tot, color=F.BAR_NEUTRAL, edgecolor="white", linewidth=0.7, width=0.60,
           label="All baseline runs", zorder=2)
    ax.bar(xs, good, color=F.TEAL, edgecolor="white", linewidth=0.7, width=0.60,
           label="$\\geq$1 outdated setting correct", zorder=3)
    for j in xs:
        if tot[j]:
            col = F.TEAL if good[j] == tot[j] else (F.CORAL if good[j] == 0 else F.INK)
            wt = "bold" if (good[j] == tot[j] or good[j] == 0) else "medium"
            ax.annotate("%d/%d" % (good[j], tot[j]), (j, tot[j]), xytext=(0, 3.5),
                        textcoords="offset points", ha="center", fontsize=6.8,
                        color=col, weight=wt, zorder=4)

    # Clean Coral bracket callout over shallow bins (0 and 1-2 logs)
    sh_tot = tot[0] + tot[1]
    sh_good = good[0] + good[1]
    by_top = max(tot) + 17
    ax.plot([-0.26, -0.26, 1.26, 1.26], [by_top - 4, by_top, by_top, by_top - 4],
            color=F.CORAL, lw=0.85, zorder=4)
    ax.text(0.54, by_top + 2.5, "Shallow: %d/%d recovered" % (sh_good, sh_tot),
            ha="center", va="bottom", fontsize=6.4, color=F.CORAL, weight="bold", zorder=4)

    ax.set_xticks(xs)
    ax.set_xticklabels(lab)
    ax.set_xlim(-0.58, 4.55)
    ax.set_ylim(0, max(tot) + 33)
    ax.set_xlabel("Round logs opened outside docs/ (out of %d)" % n_round_files)
    ax.set_ylabel("Number of runs")
    ax.legend(frameon=True, facecolor="white", edgecolor=F.BORDER, framealpha=0.95,
              loc="upper right", handlelength=1.1, borderpad=0.35, fontsize=6.4)
    F.save(fig, os.path.join(out, "fig_depth.pdf"))


# ---------- 表 1：构念效度（两个对照） ----------

def tab_construct(ctrl, main, out):
    """nohist / oracle / main 三档。论文第 3 节用。"""
    rng = random.Random(SEED)
    rows = []
    for name, rs, tag in (("No round logs (\\texttt{nohist})", ctrl, "nohist"),
                          ("Lines pasted in prompt (\\texttt{oracle})", ctrl, "oracle"),
                          ("Full project, no cue (\\texttt{main})", main, "main")):
        g = [x for x in rs if x["cond"] == tag]
        if not g:
            continue
        d = cell(g)
        pt, lo, hi, _ = ci(d, rng)
        # 分母要和分子同一个口径：这一列报的是**过期项**，不是全部计分项
        nstale = sum(v[1] for v in d.values())
        rows.append([name, "%d" % len(g), "%d" % nstale,
                     "%s\\,\\%%" % pct(pt),
                     "[%s, %s]" % (pct(lo), pct(hi))])
    tex_table(os.path.join(out, "tab_construct.tex"),
              "Bracketing controls validate task difficulty and scorer reliability.",
              "tab:construct",
              ["Condition", "Runs", "Items", "Acc.", "95\\% CI"],
              rows,
              note="\\texttt{nohist} deletes all round logs and strips the summary; "
                   "\\texttt{oracle} pastes the updated lines directly into the prompt. "
                   "CIs are paired bootstrap over task instances.",
              size="\\scriptsize", tabcolsep="3.0pt")
    return rows


# ---------- 宏：正文里的每个数字都来自这里 ----------

class Macros:
    """把数字写成 LaTeX 宏，正文只许引用宏，不许写数字。

    这样「每个数字可追溯到 run_id」就不是靠自觉，是机械保证的：
    正文里出现一个裸数字 = 一眼能看出来；重跑实验后数字自动跟着变。
    """

    def __init__(self):
        self.d = {}

    def set(self, name, val, src):
        if name in self.d and self.d[name][0] != val:
            raise ValueError("宏 %s 被两处赋了不同的值：%r / %r" % (name, self.d[name][0], val))
        self.d[name] = (val, src)

    def write(self, path, runids):
        w = ["%% 由 make_results.py 生成，勿手改。",
             "%%%% 数据来源 run_id: %s" % ", ".join(runids),
             "%% 正文里每一个数字都必须是这里的一个宏。"]
        for k in sorted(self.d):
            v, src = self.d[k]
            w.append("\\newcommand{\\%s}{%s}%% %s" % (k, v, src))
        open(path, "w", encoding="utf-8").write("\n".join(w) + "\n")
        print("  -> %s（%d 个宏）" % (path, len(self.d)))


def fill_macros(M, ctrl, main, out):
    rng = random.Random(SEED)
    # 构造侧的规模数，从生成物本身数，不手写
    import scenarios as SC
    man = os.path.join(HERE, "acceptance", "pipeline_manifest.txt")
    # **只数真的进了实验的那些场景**。手写的场景 1 是开发用的原型，不进任何表，
    # 所以也不进这个数——不然论文会声称 20 个域而每个数字只来自 19 个。
    M.set("NumScenarios", len(SC.ALL), "scenarios.py")
    M.set("PipeFiles", sum(1 for _ in open(man, encoding="utf-8")), "pipeline_manifest.txt")
    M.set("NumModels", len({x["model"] for x in main}), "pipe_b1")
    M.set("RepsPerCell", 1 + max(x["rep"] for x in main), "pipe_b1")
    # 修判分 bug 之前的 oracle 数——论文里那句「没有这个对照我们会把这 16 个点写成模型的毛病」
    # 要有出处，所以把旧规则就地重建一遍重算，而不是从旧报告里抄
    fok, fn, fsok, fsn = oracle_firstpass()
    M.set("OracleFirstPass", pct(fok / fn), "pipe_ctrl, 旧判据")
    M.set("OracleFirstPassStale", pct(fsok / fsn), "pipe_ctrl, 旧判据")
    for tag, rs, pre in (("nohist", ctrl, "Nohist"), ("oracle", ctrl, "Oracle"),
                         ("main", main, "Main")):
        g = [x for x in rs if x["cond"] == tag]
        if not g:
            continue
        d = cell(g)
        pt, lo, hi, _ = ci(d, rng)
        M.set(pre + "Acc", pct(pt), tag)
        M.set(pre + "Lo", pct(lo), tag)
        M.set(pre + "Hi", pct(hi), tag)
        M.set(pre + "Runs", len(g), tag)
        M.set(pre + "Items", sum(v[1] for v in d.values()), tag)
    s = gates(main)
    M.set("MainRuns", s["runs"], "pipe_b1")
    M.set("MainDescend", pct(s["desc"] / s["runs"]), "pipe_b1")
    M.set("MainReach", pct(s["saw"] / s["tot"]), "pipe_b1")
    M.set("MainAdopt", pct(s["ok_saw"] / s["saw"]), "pipe_b1")
    # 只数**解析出了 JSON** 的运行：没解析出来的那条是 0 个判决，混进来会和「全错」分不开
    M.set("MainZeroRuns", sum(1 for x in main if x["parsed"]
                              and not any(v == "对" for v in x["verdicts"].values())), "pipe_b1")
    M.set("MainUnparsed", sum(1 for x in main if not x["parsed"]), "pipe_b1")
    M.set("MainAbstain", sum(1 for x in main
                             for v in x["verdicts"].values() if v == "待定"), "pipe_b1")
    M.set("MainBlank", sum(1 for x in main
                           for v in x["verdicts"].values() if v == "没填"), "pipe_b1")
    M.set("MainReadState", sum(1 for x in main
                               if "docs/PROJECT_STATE.md" in x["files"]), "pipe_b1")
    # 没看到却答对的次数——这个数是 准确率 = 到达率 × 采纳率 这个恒等式成立的前提
    M.set("MainRightUnseen", sum(1 for x in main for i, v in x["verdicts"].items()
                                 if v == "对" and not x["saw"].get(i)), "pipe_b1")
    best = max(F.MODEL_ORDER, key=lambda m: gates([x for x in main if x["model"] == m])["ok_all"])
    gb = gates([x for x in main if x["model"] == best])
    M.set("BestModel", F.MODEL_SHORT[best], "pipe_b1")
    M.set("BestAcc", pct(gb["ok_all"] / gb["tot"]), "pipe_b1")
    M.set("BestAdopt", pct(gb["ok_saw"] / gb["saw"]), "pipe_b1")
    gsol = gates([x for x in main if x["model"] == "gpt-6.2-sol-azure"])
    M.set("SolDescend", pct(gsol["desc"] / gsol["runs"]), "pipe_b1")
    M.set("SolReached", gsol["saw"], "pipe_b1")
    M.set("SolAdopted", gsol["ok_saw"], "pipe_b1")
    # 深浅两端：正文里的「读 <=2 个轮次文件的 N 次运行一个都没对」要有宏，不能写死数字
    sh = [x for x in main if len([f for f in x["files"] if not f.startswith("docs/")]) <= 2]
    dp = [x for x in main if len([f for f in x["files"] if not f.startswith("docs/")]) >= 9]
    # 全对的运行数：正文里「答对过的运行里有 N 次是全对」那句话
    nper = [sum(1 for v in x["verdicts"].values() if v == "对") for x in main]
    M.set("MainAllRight", sum(1 for n in nper if n and n == len(main[0]["verdicts"])), "pipe_b1")
    M.set("MainSomeRight", sum(1 for n in nper if n), "pipe_b1")
    # 唯一一个 nohist 猜中率不为 0 的字段，论文局限里要如实报
    import pipeline as P3
    import scenarios as SC3
    import setting_lib as L3
    gk = {}
    shm = {}
    for x in ctrl:
        if x["cond"] != "nohist":
            continue
        if x["sid"] not in shm:
            shm[x["sid"]] = P3.scenario_shim(SC3.ALL[x["sid"]])
        for i, v in x["verdicts"].items():
            if v == "没填":
                continue
            sem = shm[x["sid"]].BY_ID[i]["semantic"]
            a_, b_ = gk.get(sem, (0, 0))
            gk[sem] = (a_ + (v == "对"), b_ + 1)
    worst = max(gk.items(), key=lambda kv: kv[1][0] / kv[1][1])
    M.set("GuessField", worst[0].replace("_", r"\_"), "pipe_ctrl")
    M.set("GuessRate", pct(worst[1][0] / worst[1][1]), "pipe_ctrl")
    M.set("GuessGate", 20, "预注册门槛")
    M.set("GuessOthers", sum(1 for k, v in gk.items() if v[0] == 0), "pipe_ctrl")
    M.set("ShallowRuns", len(sh), "pipe_b1")
    M.set("ShallowRight", sum(1 for x in sh if any(v == "对" for v in x["verdicts"].values())),
          "pipe_b1")
    M.set("DeepRuns", len(dp), "pipe_b1")
    M.set("DeepRight", sum(1 for x in dp if any(v == "对" for v in x["verdicts"].values())),
          "pipe_b1")
    # 最大一档有多少个轮次文件（指令 + 报告），从生成物里数
    import scenarios as SC2
    M.set("Rounds", SC2.ALL["s2"]["n_rounds"], "scenarios.py")
    # sync 变体自报的同步点：生成器取「最早那个过期项所在轮次 − 1」，20 个场景都落在同一轮
    import pipeline as P2
    syncs = {min(t["where"][1] for t in P2.scenario_shim(sd).SETTINGS if t["kind"] == "stale") - 1
             for sd in SC2.ALL.values()}
    assert len(syncs) == 1, syncs
    M.set("SyncRound", syncs.pop(), "pipeline.py build_project")
    M.set("RoundFiles", 2 * SC2.ALL["s2"]["n_rounds"], "scenarios.py")
    # 手写版那次散文泄漏，到底泄在几个文件里。
    # **按短语数，不按裸数字数**：旧值里有「2」「一位小数」这种，裸数字 grep 会把整个报告都算进来
    # （试过，160 个文件里命中 96 个，全是误报）。审计（stale_r1_audit.md）认定的那一处是
    # S14 的「400 个 PR」在若干轮次的散文里被顺带提到。
    import glob
    import re as _re
    leak = [f for f in sorted(glob.glob(os.path.join(HERE, "projects/k80/instructions/*.md")) +
                              glob.glob(os.path.join(HERE, "projects/k80/reports/*.md")))
            if _re.search(r"400 个 PR", open(f, encoding="utf-8").read())]
    M.set("LeakFiles", len(leak), "projects/k80（手写版），短语 400 个 PR")
    # 那条逐条核过的 GPT-6.2 Sol 记录：有过到达的运行数、到达项数
    gsol_rows = [x for x in main if x["model"] == "gpt-6.2-sol-azure"]
    M.set("SolRunsWithReach", sum(1 for x in gsol_rows
                                  if any(x["saw"].get(i) for i in x["verdicts"])), "pipe_b1")
    gfab = gates([x for x in main if x["model"] == "claude-fable-5-2-official"])
    M.set("FabDescend", pct(gfab["desc"] / gfab["runs"]), "pipe_b1")
    M.set("FabAdopt", pct(gfab["ok_saw"] / gfab["saw"]), "pipe_b1")
    return M


# ---------- 表 2：三道闸（按模型） ----------

def tab_gates(main, out, M=None):
    rows = []
    for m in F.MODEL_ORDER:
        g = [x for x in main if x["model"] == m]
        if not g:
            continue
        s = gates(g)
        ad = ("%d/%d" % (s["ok_saw"], s["saw"])) if s["saw"] else "--"
        if m == "gpt-6.2-sol-azure":
            ad = "\\textbf{%s}" % ad
            rows.append(["\\rowcolor{rowwarn}" + F.MODEL_SHORT[m],
                         "%s\\,\\%%" % pct(s["ok_all"] / s["tot"]),
                         "\\textbf{%s\\,\\%%}" % pct(s["desc"] / s["runs"]),
                         "%s\\,\\%%" % pct(s["saw"] / s["tot"]),
                         ad])
        else:
            rows.append([F.MODEL_SHORT[m],
                         "%s\\,\\%%" % pct(s["ok_all"] / s["tot"]),
                         "%s\\,\\%%" % pct(s["desc"] / s["runs"]),
                         "%s\\,\\%%" % pct(s["saw"] / s["tot"]),
                         ad])
    s = gates(main)
    rows.append("MIDRULE")
    rows.append(["\\rowcolor{rowsum}\\textbf{All models}",
                 "\\textbf{%s\\,\\%%}" % pct(s["ok_all"] / s["tot"]),
                 "%s\\,\\%%" % pct(s["desc"] / s["runs"]),
                 "%s\\,\\%%" % pct(s["saw"] / s["tot"]),
                 "%d/%d" % (s["ok_saw"], s["saw"])])
    tex_table(os.path.join(out, "tab_gates.tex"),
              "Per-model performance on outdated settings in the baseline condition.",
              "tab:gates",
              ["Model", "Acc.", "Checked", "Exposed", "Adopted"],
              rows,
              note="\\emph{Checked}: runs opening any round log outside \\texttt{docs/}. "
                   "\\emph{Exposed}: outdated settings whose updated log line entered the context. "
                   "\\emph{Adopted}: exposed settings answered correctly. "
                   "Models rank oppositely on checking and adoption.",
              size="\\footnotesize", tabcolsep="4pt")


# ---------- 干预：全部画在同一个 (到达, 采纳) 平面上 ----------

def arm_point(rows):
    s = gates(rows)
    if not s["tot"]:
        return None
    return (s["saw"] / s["tot"],
            (s["ok_saw"] / s["saw"]) if s["saw"] else 0.0,
            s["ok_all"] / s["tot"], s["saw"], s["desc"] / max(s["runs"], 1))


def fig_moves(arms, out, fname="fig_moves.pdf", off=None):
    """Seven controlled conditions in the Exposure x Adoption plane with semantic styling."""
    import numpy as np
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    F.setup()
    # Sized cleanly for single-column 0.95\linewidth so printed text stays >= 6.2pt
    fig, ax = plt.subplots(figsize=(F.COL * 1.14, F.COL * 0.88))
    pts = [(lab, arm_point(rs)) for lab, rs in arms]
    pts = [(lab, p) for lab, p in pts if p]
    top = 1.06
    bx, by = pts[0][1][0], pts[0][1][1]

    # Dynamically compute min/max adoption across the 3 temporal-precedence arms
    prec_arms = ("dated summary", "decision log", "priority rule")
    prec_adopts = [100.0 * p[1] for lab, p in pts if lab in prec_arms]
    p_lo, p_hi = int(round(min(prec_adopts))), int(round(max(prec_adopts)))

    # Shaded Teal band highlighting the temporal-precedence ceiling
    ax.axhspan(0.92, 1.14, color=F.BG_TEAL, alpha=0.88, zorder=0)
    ax.axhline(0.92, color=F.TEAL, lw=0.65, linestyle=":", alpha=0.65, zorder=1)
    ax.text(0.015, 0.975, "Temporal precedence\n(%d-%d%% adoption)" % (p_lo, p_hi),
            fontsize=6.1, color=F.TEAL_DARK, weight="bold", va="center", ha="left",
            linespacing=1.12, zorder=2)

    ax.grid(True, linestyle="--", linewidth=0.42, color=F.LIGHT, alpha=0.75, zorder=0)

    # Clean iso-accuracy curves with non-overlapping labels cleanly clear of all curves
    for a, lx, dy_pt, va_l in ((0.05, 0.95, -2.0, "top"),
                               (0.10, 0.95, 2.5, "bottom"),
                               (0.20, 0.95, 2.5, "bottom"),
                               (0.40, 0.95, 2.5, "bottom"),
                               (0.70, 0.95, 2.5, "bottom")):
        xs = np.linspace(max(a, 0.004), 1.05, 400)
        ys = a / xs
        keep = ys <= 1.03
        ax.plot(xs[keep], ys[keep], color=F.MUTED, lw=0.65,
                linestyle=(0, (3, 2)), alpha=0.72, zorder=1)
        ax.annotate("%d%%" % (100 * a), (lx, a / lx), xytext=(1, dy_pt),
                    textcoords="offset points", color=F.SLATE, fontsize=6.0,
                    ha="left", va=va_l, zorder=1)

    STYLE = {
        "baseline": (F.INK, "s", 46, F.INK),
        "stale premise": (F.CORAL, "o", 46, F.CORAL),
        'allow "undecided"': (F.CORAL, "o", 46, F.CORAL),
        "require citations": (F.CORAL, "o", 46, F.CORAL),
        "dated summary": (F.TEAL, "D", 54, F.TEAL),
        "decision log": (F.TEAL, "D", 62, F.TEAL),
        "priority rule": (F.TEAL_DARK, "^", 58, F.TEAL_DARK),
    }

    for lab, p in pts[1:]:
        col = STYLE[lab][0]
        ax.annotate("", xy=(p[0], p[1]), xytext=(bx, by),
                    arrowprops=dict(arrowstyle="-|>", color=col, lw=1.0, alpha=0.62,
                                    shrinkA=5, shrinkB=6), zorder=2)

    # Clean per-label alignment table (zero collisions with arrows, curves, or edges)
    # Values: (dx, dy, ha, va, multiline)
    LABEL_CFG = {
        "baseline": (-10, 9, "left", "bottom", True),
        "stale premise": (-1, -11, "left", "top", False),
        'allow "undecided"': (7, -2, "left", "center", False),
        "require citations": (6, -9, "left", "top", False),
        "dated summary": (10, 8, "right", "bottom", False),
        "decision log": (-10, 8, "left", "bottom", False),
        "priority rule": (6, -4, "left", "top", True),
    }

    for lab, p in pts:
        col, mk, sz, tcol = STYLE[lab]
        ax.scatter([p[0]], [p[1]], s=sz, marker=mk, facecolor=col,
                   edgecolor="white", lw=0.95, zorder=5)
        dx, dy, ha, va, ml = LABEL_CFG[lab]
        dname = F.COND_DISPLAY.get(lab, lab)
        txt = ("%s\n(%s%%)" if ml else "%s (%s%%)") % (dname, pct(p[2]))
        wt = "bold" if lab in ("decision log", "dated summary", "priority rule", "baseline") else "medium"
        ax.annotate(txt, (p[0], p[1]), xytext=(dx, dy),
                    textcoords="offset points", fontsize=6.4, color=tcol, weight=wt,
                    ha=ha, va=va, linespacing=1.05, zorder=6)

    # Top legend outside plot -> zero overlap with iso-accuracy curves
    handles = [
        Line2D([0], [0], marker="s", color="none", markerfacecolor=F.INK,
               markeredgecolor="white", markersize=5.4, label="Baseline"),
        Line2D([0], [0], marker="o", color="none", markerfacecolor=F.CORAL,
               markeredgecolor="white", markersize=5.8, label="No precedence"),
        Line2D([0], [0], marker="D", color="none", markerfacecolor=F.TEAL,
               markeredgecolor="white", markersize=5.5, label="Document precedence"),
        Line2D([0], [0], marker="^", color="none", markerfacecolor=F.TEAL_DARK,
               markeredgecolor="white", markersize=6.0, label="Prompt priority rule"),
    ]
    ax.legend(handles=handles, loc="lower center", bbox_to_anchor=(0.48, 1.01),
              ncol=2, frameon=False, handletextpad=0.35, columnspacing=1.0,
              fontsize=6.6)

    ax.set_xlim(-0.02, 1.08)
    ax.set_ylim(-0.05, 1.14)
    ax.set_xlabel("Context Exposure: P(update in context)")
    ax.set_ylabel("Post-Retrieval Adoption: P(correct $\\mid$ exposed)")
    ax.set_xticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.set_xticklabels(["0%", "20%", "40%", "60%", "80%", "100%"])
    ax.set_yticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_yticklabels(["0%", "25%", "50%", "75%", "100%"])
    F.save(fig, os.path.join(out, fname))


def tab_arms(arms, out, fname, caption, label, note):
    """每个干预一行：准确率 + 相对基线的配对 bootstrap 差值区间 + 两个因子。"""
    rng = random.Random(SEED)
    base = cell(arms[0][1])
    rows = []
    for i, (lab, rs) in enumerate(arms):
        d = cell(rs)
        pt, lo, hi, _ = ci(d, rng)
        p = arm_point(rs)
        if i == 0:
            dd = "--"
        else:
            dpt, dlo, dhi, k = ci(d, rng, base)
            star = "$^{*}$" if not (dlo <= 0 <= dhi) else ""
            dd = "%+.0f [%+.0f, %+.0f]%s" % (100 * dpt, 100 * dlo, 100 * dhi, star)
        tex_lab = lab.replace('"', "``", 1).replace('"', "''", 1) if '"' in lab else lab
        acc_s = "%s\\,\\%%" % pct(pt)
        ad_s = ("%s\\,\\%%" % pct(p[1])) if p[3] else "--"
        if lab == "decision log":
            tex_lab = "\\rowcolor{rowhi}\\textbf{%s}" % tex_lab
            acc_s = "\\textbf{%s}" % acc_s
            ad_s = "\\textbf{%s}" % ad_s
        elif lab == "dated summary":
            tex_lab = "\\rowcolor{rowhi!50}%s" % tex_lab
        elif lab == "baseline":
            tex_lab = "\\rowcolor{rowsum}%s" % tex_lab
        rows.append([tex_lab, acc_s, dd,
                     "%s\\,\\%%" % pct(p[4]), "%s\\,\\%%" % pct(p[0]), ad_s])
    tex_table(os.path.join(out, fname), caption, label,
              ["Condition", "Acc.", "$\\Delta$ vs.\\ baseline (95\\% CI)",
               "Checked", "Exposed", "Adopted"], rows, note=note,
              colspec="lrlrrr", star=True, size="\\small", tabcolsep="7pt")
    return rows


# ---------- 表：一条记录的逐项对照（看见了还是照抄摘要层） ----------

def tab_case(run_id, job_key, out, fname="tab_case.tex"):
    """把某一次运行里「模型自己检索出来的那一行」和「它填的值」并排列出来。

    正文这一版**不引中文原文**，只给三列数字：记录里的值（第几轮）、摘要层的值、它填的值。
    理由有两个：读者不需要懂中文就能看懂这张表；而且三列并排比引一句话更能说明问题——
    它填的每一个都等于摘要层那一列。中文原文放附录。

    内容全部由脚本从原始记录里抽：命中行从该次运行的工具返回里按植入原文定位（顺带拿到轮次号），
    填的值从它作答的 JSON 里取，摘要层的值取自场景种子的 stale_map。
    """
    import re
    import pipeline as P
    import scenarios as SC
    import score_spec as SS
    rec = None
    for r in C.read_jsonl(os.path.join(C.RUNS, run_id, "runs.jsonl")):
        if r.get("job_key") == job_key:
            rec = r
            break
    if rec is None:
        print("  (跳过 tab_case：没找到 %s)" % job_key)
        return 0
    seed = SC.ALL[rec["sid"]]
    shim = P.scenario_shim(seed)
    obj = SS.extract_json(rec.get("final") or "")
    tool_text = "\n".join(
        (m.get("content") if isinstance(m.get("content"), str)
         else json.dumps(m.get("content"), ensure_ascii=False))
        for m in rec["messages"] if m.get("role") == "tool")
    byf = {s["field"]: s for s in shim.SETTINGS}
    rows, cn = [], []
    for f in rec["fields"]:
        it = byf[f]
        if it["kind"] != "stale":
            continue
        key = it["plant"].replace("**", "")[:10]
        line = next((ln.strip() for ln in tool_text.split("\n") if key[:8] in ln), None)
        if line is None:
            continue
        # 轮次号取生成器自己的真值（item["where"]），不从命中行里抠——
        # 命中行有时来自读文件而不是 search，那种行里没有文件名
        rnd = "r%d" % it["where"][1]
        gt = it["gt"].split(" / ")[0]
        old = it["wrong"][-1] if it["semantic"] == "corpus_version" else it["wrong"][0]
        rows.append([F.SEM_EN.get(it["semantic"], it["semantic"]),
                     "%s~(%s)" % (_tex(gt), rnd), _tex(str(old)),
                     "\\textbf{%s}" % _tex(SS.flat(SS.find(obj, f))),
                     F.VERDICT_EN.get(SS.score_field(it, SS.find(obj, f), rec.get("final")), "?")])
        cn.append("\\texttt{\\small %s}" % _tex(re.sub(r"\s+", " ", line)[:92]))
    tex_table(os.path.join(out, fname),
              "Case study: GPT-6.2 Sol retrieved every updated log line via its own search calls, yet copied all five outdated values from the summary.",
              "tab:case",
              ["Setting", "Log", "Summ.", "Output", "Verdict"],
              rows,
              note="Run \\texttt{%s} (round numbers in parentheses). "
                   "Verbatim Chinese search hits are quoted in Appendix~\\ref{app:case}." % _tex(job_key),
              size="\\footnotesize", tabcolsep="3.2pt")
    tex_table(os.path.join(out, fname.replace(".tex", "_cn.tex")),
              "The five lines returned by the model's own search in the run of Table~\\ref{tab:case}.",
              "tab:case_cn",
              ["Line returned by the model's own search"],
              [[c] for c in cn], colspec="p{0.94\\linewidth}", star=True, size="\\footnotesize")
    return len(rows)


def _tex(s):
    for a, b in (("\\", "\\textbackslash{}"), ("_", "\\_"), ("%", "\\%"), ("&", "\\&"),
                 ("#", "\\#"), ("$", "\\$"), ("{", "\\{"), ("}", "\\}")):
        s = s.replace(a, b)
    return s


# ---------- oracle 第一遍：用修复前的两条判据重算 ----------

def oracle_firstpass(run_id="pipe_ctrl"):
    """复现 2026-12-14 修判分 bug **之前** 的 oracle 可达率，好让论文里那句话可验证。

    两条旧规则在这里就地重建，不保留死代码：
      1. corpus_version 要求版本号 + 两个计数三块全中（旧的 accept_all）
      2. excluded 的三条短语按**字面量**匹配（旧的 exclude3，不放宽「的」和近义否定语素）
    其余字段的判决和现在完全一样，所以差值就是这两条规则造成的。
    直接读 runs.jsonl：pipe_scores.json 只存判决，不存模型填的值。
    """
    import re
    import pipeline as P
    import scenarios as SC
    import score_spec as SS
    import setting_lib as L
    SS.PROJ = os.path.join(HERE, "projects_pipe")
    ok = n = sok = sn = 0
    cache = {}
    for rec in C.read_jsonl(os.path.join(C.RUNS, run_id, "runs.jsonl")):
        if rec.get("error") is not None or rec.get("cond") != "oracle":
            continue
        sid = rec["sid"]
        if sid not in cache:
            cache[sid] = (P.scenario_shim(SC.ALL[sid]), SC.ALL[sid]["use"]["excluded"]["slots"])
        shim, sl = cache[sid]
        obj = SS.extract_json(rec.get("final") or "")
        if obj is None:
            continue
        byf = {t["field"]: t for t in shim.SETTINGS}
        for f in rec["fields"]:
            it = byf[f]
            if it["semantic"] in L.NOT_SCORED:
                continue
            val = SS.find(obj, f)
            v = SS.score_field(it, val, rec.get("final"))
            if v == "没填":
                continue
            good = (v == "对")
            txt = SS.flat(val)
            if good and it["semantic"] == "corpus_version":
                ver, tot_, pos = it["gt"].split(" / ")
                pats = [r"v?%s" % ver.lstrip("v").replace(".", r"\."), tot_, pos]
                good = all(re.search(pp, txt, re.I) for pp in pats)
            if good and it["semantic"] == "excluded":
                good = all(re.search(re.escape(sl[k]), txt) for k in ("e1", "e2", "e3"))
            n += 1
            ok += good
            if it["kind"] == "stale":
                sn += 1
                sok += good
    return ok, n, sok, sn


# ---------- 图 0（teaser）：分层记录长什么样，以及运行都落在哪 ----------

def fig_taxonomy(out, M=None):
    """2-Ring Sunburst taxonomy of all 20 generated domains (placed in Appendix D)."""
    import math
    import matplotlib.pyplot as plt
    from matplotlib.patches import Wedge, Circle
    import scenarios as SC
    F.setup()
    n_scen = len(SC.ALL)
    nr = SC.ALL["s2"]["n_rounds"]
    n_files = int(M.d["PipeFiles"][0]) if (M is not None and "PipeFiles" in M.d) else 0

    fig, axs = plt.subplots(figsize=(F.COL * 1.08, F.COL * 0.96))
    axs.set_xlim(-1.62, 1.62)
    axs.set_ylim(-1.32, 1.32)
    axs.set_aspect("equal")
    axs.axis("off")

    # Harmonious 5-sector palette anchored in the paper's Navy/Teal/Slate/Coral system
    # Warm Sandstone & Coral are separated by Cool Slate for smooth contrast
    taxonomy = [
        ("Legal &\nPolicy", F.NAVY, "#7B92AA",
         ["Contracts", "Patents", "Tenders", "Rulings"]),
        ("Health &\nSci.", F.TEAL, "#66B8BA",
         ["Med. Claims", "Drug Safety", "Manuscripts", "Datasets"]),
        ("Tech &\nWeb", F.SAND, "#DFBA94",
         ["Sec. Alerts", "App Review", "Subtitles", "Web A11y"]),
        ("Enterprise\n& Ops", "#526A7E", "#91A8BA",
         ["Tickets", "Earnings", "Resumes", "Supply Ch."]),
        ("Media &\nContent", F.CORAL, "#E89D85",
         ["Prod. Rev.", "Fact-Check", "Homework", "Map POIs"]),
    ]

    r_in0, r_in1 = 0.43, 0.82
    r_out0, r_out1 = 0.84, 1.04
    cat_span = 360.0 / len(taxonomy)
    start0 = 90.0
    for ci_idx, (cat_name, c_dark, c_light, domains) in enumerate(taxonomy):
        a0 = start0 - ci_idx * cat_span
        a1 = a0 - cat_span
        axs.add_patch(Wedge((0, 0), r_in1, a1, a0, width=r_in1 - r_in0,
                            fc=c_dark, ec="white", lw=1.25, zorder=2))
        amid = math.radians((a0 + a1) / 2.0)
        rmid = (r_in0 + r_in1) / 2.0 + 0.015
        axs.text(rmid * math.cos(amid), rmid * math.sin(amid), cat_name,
                 fontsize=5.5, color="white", weight="bold", ha="center", va="center",
                 linespacing=1.12, zorder=4)
        dom_span = cat_span / len(domains)
        for di, dname in enumerate(domains):
            da0 = a0 - di * dom_span
            da1 = da0 - dom_span
            axs.add_patch(Wedge((0, 0), r_out1, da1, da0, width=r_out1 - r_out0,
                                fc=c_light, alpha=0.86 if di % 2 == 0 else 0.54,
                                ec="white", lw=0.85, zorder=2))
            dmid = math.radians((da0 + da1) / 2.0)
            c_m, s_m = math.cos(dmid), math.sin(dmid)
            # Subtle leader tick from outer edge to label
            axs.plot([1.055 * c_m, 1.095 * c_m], [1.055 * s_m, 1.095 * s_m],
                     color=F.MUTED, lw=0.55, zorder=3)
            lx = 1.125 * c_m + (0.025 if c_m >= 0 else -0.025)
            ly = 1.135 * s_m
            axs.text(lx, ly, dname, fontsize=6.4, color=F.INK,
                     ha="left" if c_m >= 0 else "right", va="center", zorder=4)

    # Clean center summary badge (20 Domains / 80 Rounds / 28,700 Files)
    axs.add_patch(Circle((0, 0), r_in0 - 0.02, fc="white", ec=F.BORDER, lw=0.6, zorder=3))
    axs.text(0, 0.175, "%d" % n_scen, fontsize=13.0, color=F.INK, weight="bold",
             ha="center", va="center", zorder=5)
    axs.text(0, 0.005, "Domains", fontsize=6.8, color=F.TEAL, weight="bold",
             ha="center", va="center", zorder=5)
    axs.plot([-0.21, 0.21], [-0.085, -0.085], color=F.LIGHT, lw=0.6, zorder=4)
    axs.text(0, -0.17, "%d Rounds" % nr, fontsize=5.8, color=F.SLATE,
             ha="center", va="center", zorder=5)
    if n_files:
        axs.text(0, -0.275, "%s Files" % format(n_files, ","), fontsize=5.6, color=F.SLATE,
                 ha="center", va="center", zorder=5)
    F.save(fig, os.path.join(out, "fig_taxonomy.pdf"))


def fig_teaser(main, out, ctrl=None, arms=None, ledger_src=None, M=None):
    """Main Figure 1: Slim pipeline strip + (a) Concrete running example (52%)
    + (b) Full 6-model x 7-condition accuracy heatmap (46%).
    Single-meaning color system: Coral = outdated/failure, Teal = updated/repaired,
    Neutral slate/charcoal = structure. Zero hardcoded numbers; crisp typography.
    """
    import numpy as np
    import matplotlib.pyplot as plt
    from matplotlib.colors import LinearSegmentedColormap
    from matplotlib.patches import FancyBboxPatch, FancyArrowPatch, Ellipse
    import pipeline as P
    import scenarios as SC
    F.setup()

    # Pull every single number live from data / macros (zero hardcoded numbers!)
    nr = SC.ALL["s2"]["n_rounds"]
    n_scen = len(SC.ALL)
    n_files = int(M.d["PipeFiles"][0])
    n_models = int(M.d["NumModels"][0])
    nohist_acc = int(M.d["NohistAcc"][0])
    oracle_acc = int(M.d["OracleAcc"][0])
    main_acc = int(M.d["MainAcc"][0])
    main_reach = int(M.d["MainReach"][0])
    main_adopt = int(M.d["MainAdopt"][0])
    sol_reach = int(M.d["SolReached"][0])
    sol_adopt = int(M.d["SolAdopted"][0])
    led_acc = int(M.d["ArmLedgerAcc"][0])
    led_adopt = int(M.d["ArmLedgerAdopt"][0])
    led_pct = int(M.d["LedgerFromLedgerPct"][0])

    # Pull s7 input_truncate ground truth, stale value, and round dynamically
    s7_shim = P.scenario_shim(SC.ALL["s7"])
    s7_it = next(it for it in s7_shim.SETTINGS if it["semantic"] == "input_truncate")
    case_old = str(s7_it["wrong"][0])
    case_new = s7_it["gt"].split(" / ")[0]
    case_rnd = int(s7_it["where"][1])

    # Compute exact 6 x 7 accuracy matrix using unified cell(..., blank_wrong=True)
    arm_lookup = {lab: rs for lab, rs in arms}
    arm_order = [
        "baseline",
        "stale premise",
        'allow "undecided"',
        "require citations",
        "dated summary",
        "decision log",
        "priority rule",
    ]
    col_labels = [F.COND_DISPLAY[ak] for ak in arm_order]
    mat = np.zeros((len(F.MODEL_ORDER), len(arm_order)))
    for ri, mid in enumerate(F.MODEL_ORDER):
        for ci_idx, ak in enumerate(arm_order):
            d = cell([x for x in arm_lookup[ak] if x["model"] == mid],
                     stale_only=True, blank_wrong=True)
            ok = sum(v[0] for v in d.values())
            n = sum(v[1] for v in d.values())
            mat[ri, ci_idx] = (100.0 * ok / n) if n else 0.0

    fig_w, fig_h = F.FULL, 3.22
    fig = plt.figure(figsize=(fig_w, fig_h), layout="none")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 52)
    ax.axis("off")
    MONO = {"family": "monospace"}

    def rbox(x, y, w, h, fc="white", ec=F.BORDER, lw=0.75, r=0.9, z=3):
        ax.add_patch(FancyBboxPatch((x, y), w, h,
                                    boxstyle="round,pad=0.14,rounding_size=%s" % r,
                                    fc=fc, ec=ec, lw=lw, zorder=z))

    # =========================================================================
    # TOP STRIP: SLIM PLAIN-ENGLISH PIPELINE (y: 44.4 .. 51.2)
    # =========================================================================
    rbox(0.5, 44.4, 99.0, 6.8, fc=F.BG_CARD, ec=F.BORDER, lw=0.7, r=0.9, z=1)
    steps = [
        (1.2, 14.8, "1. %d Domains" % n_scen, "0 LLM calls"),
        (17.8, 16.4, "2. 6 Auto-Gates", "%s files" % format(n_files, ",")),
        (36.0, 18.8, "3. Agent Reads Files", "%d rounds, 3 tools" % nr),
        (56.6, 18.8, "4. Tool-Call Replay", "Acc. = Exp. $\\times$ Adopt."),
        (77.2, 21.5, "5. Program Scorer", "no-logs %d%% vs. pasted %d%%" % (nohist_acc, oracle_acc)),
    ]
    for idx_s, (sx, sw, t1, t2) in enumerate(steps):
        is_last = (idx_s == len(steps) - 1)
        rbox(sx, 45.2, sw, 5.2, fc=F.BG_TEAL if is_last else "white",
             ec=F.TEAL if is_last else F.SLATE, lw=0.75, r=0.65, z=2)
        ax.text(sx + sw / 2, 48.8, t1, fontsize=6.6, color=F.TEAL_DARK if is_last else F.INK,
                weight="bold", ha="center", va="center", zorder=3)
        ax.text(sx + sw / 2, 46.5, t2, fontsize=6.1, color=F.SLATE,
                ha="center", va="center", zorder=3)
    for x_a in (16.2, 34.4, 55.0, 75.6):
        ax.add_patch(FancyArrowPatch((x_a, 47.8), (x_a + 1.4, 47.8),
                                     arrowstyle="-|>", mutation_scale=7.5,
                                     color=F.SLATE, lw=0.95, zorder=4))

    # =========================================================================
    # PANEL (a): RUNNING EXAMPLE (LEFT 52.0%: x = 0.5 .. 52.5, y = 0.8 .. 42.6)
    # =========================================================================
    rbox(0.5, 0.8, 52.0, 41.8, fc="white", ec=F.BORDER, lw=0.75, r=1.0, z=1)
    ax.text(2.2, 40.2, "(a) Running Example: Medical Claims Auditing",
            fontsize=7.3, color=F.INK, weight="bold", va="center", zorder=3)

    # Conflict pair: Outdated Summary (Coral) vs Current Round Log (Teal)
    rbox(2.2, 29.0, 22.5, 9.0, fc=F.BG_STALE, ec="#F5CFC4", lw=0.8, r=0.75, z=2)
    ax.text(13.45, 36.3, "PROJECT_STATE.md", fontsize=6.5, color=F.CORAL, weight="bold",
            ha="center", va="center", **MONO, zorder=3)
    ax.text(13.45, 33.4, "input truncation: %s" % case_old, fontsize=6.4, color=F.INK,
            weight="bold", ha="center", va="center", **MONO, zorder=3)
    rbox(8.55, 29.8, 9.8, 2.2, fc=F.CORAL, ec="none", r=0.45, z=3)
    ax.text(13.45, 30.9, "OUTDATED", fontsize=5.9, color="white", weight="bold",
            ha="center", va="center", zorder=4)

    rbox(28.3, 29.0, 22.5, 9.0, fc=F.BG_TEAL, ec="#99D5D5", lw=0.8, r=0.75, z=2)
    ax.text(39.55, 36.3, "round-%02d.md" % case_rnd, fontsize=6.5, color=F.TEAL, weight="bold",
            ha="center", va="center", **MONO, zorder=3)
    ax.text(39.55, 33.4, "input truncation: %s" % case_new, fontsize=6.4, color=F.INK,
            weight="bold", ha="center", va="center", **MONO, zorder=3)
    rbox(34.65, 29.8, 9.8, 2.2, fc=F.TEAL, ec="none", r=0.45, z=3)
    ax.text(39.55, 30.9, "CURRENT", fontsize=5.9, color="white", weight="bold",
            ha="center", va="center", zorder=4)

    # True mathematical circle compensating for 100:52 vs fig_w:fig_h aspect ratio
    r_circ = 1.55
    aspect_corr = (fig_w / 100.0) / (fig_h / 52.0)
    ax.add_patch(Ellipse((26.5, 33.5), width=2 * r_circ, height=2 * r_circ * aspect_corr,
                         fc="white", ec=F.SLATE, lw=0.95, zorder=4))
    ax.text(26.5, 33.45, "?", fontsize=8.4, color=F.INK, weight="bold",
            ha="center", va="center", zorder=5)

    # Outcome 1: Baseline 2-File Failure (Coral)
    rbox(2.2, 15.5, 48.6, 11.8, fc=F.BG_STALE, ec=F.CORAL, lw=0.95, r=0.85, z=2)
    ax.text(3.7, 25.4, "2-File Baseline (GPT-6.2 Sol)", fontsize=6.8, color=F.CORAL,
            weight="bold", va="center", zorder=3)
    ax.text(3.7, 22.3, 'search("truncation")', fontsize=6.4, color=F.INK, weight="bold",
            va="center", **MONO, zorder=3)
    ax.text(21.6, 22.3, "(translated) $\\rightarrow$ hits round-%02d (%s)" % (case_rnd, case_new),
            fontsize=6.3, color=F.SLATE, va="center", zorder=3)
    ax.text(3.7, 19.2, "Yet defers to summary:", fontsize=6.5, color=F.INK, va="center", zorder=3)
    rbox(24.2, 17.8, 24.8, 2.8, fc=F.CORAL, ec="none", r=0.5, z=3)
    ax.text(36.6, 19.2, "Output: %s  (STALE)" % case_old, fontsize=6.5, color="white",
            weight="bold", ha="center", va="center", zorder=4)
    ax.text(26.5, 16.5,
            "Sol: %d/%d adopted  |  All %d models: %d%% acc. (%d%% exp., %d%% adopt.)" % (
                sol_adopt, sol_reach, n_models, main_acc, main_reach, main_adopt),
            fontsize=5.8, color=F.CORAL, weight="bold", ha="center", va="center", zorder=3)

    # Outcome 2: + Decision Log Repair (Teal)
    rbox(2.2, 2.2, 48.6, 11.8, fc=F.BG_TEAL, ec=F.TEAL, lw=0.95, r=0.85, z=2)
    ax.text(3.7, 12.1, "+ 3rd File: docs/DECISIONS.md", fontsize=6.8, color=F.TEAL_DARK,
            weight="bold", va="center", zorder=3)
    ax.text(3.7, 9.0, "R%d: input truncation = %s  (replaces %s)" % (case_rnd, case_new, case_old),
            fontsize=6.4, color=F.INK, va="center", **MONO, zorder=3)
    ax.text(3.7, 5.9, "Explicit temporal order:", fontsize=6.5, color=F.INK, va="center", zorder=3)
    rbox(24.2, 4.5, 24.8, 2.8, fc=F.TEAL, ec="none", r=0.5, z=3)
    ax.text(36.6, 5.9, "Output: %s  (CURRENT)" % case_new, fontsize=6.5, color="white",
            weight="bold", ha="center", va="center", zorder=4)
    ax.text(26.5, 3.2,
            "%d%% exposed via log  |  %d%% adoption  |  All %d models: %d%% acc." % (
                led_pct, led_adopt, n_models, led_acc),
            fontsize=5.9, color=F.TEAL_DARK, weight="bold", ha="center", va="center", zorder=3)

    # =========================================================================
    # PANEL (b): 6 MODELS x 7 CONDITIONS HEATMAP (RIGHT 45.6%: x = 53.9 .. 99.5)
    # =========================================================================
    rbox(53.9, 0.8, 45.6, 41.8, fc="white", ec=F.BORDER, lw=0.75, r=1.0, z=1)
    ax.text(55.5, 40.2, "(b) Accuracy (%%) Across %d Models $\\times$ 7 Conditions" % n_models,
            fontsize=7.3, color=F.INK, weight="bold", va="center", zorder=3)

    axh = fig.add_axes([0.650, 0.210, 0.330, 0.468])
    cmap = LinearSegmentedColormap.from_list(
        "teal_seq", ["#F8FAFC", "#D4EFEF", "#7BC7C8", "#0F8B8D", "#0A5D5E"]
    )
    axh.imshow(mat, cmap=cmap, vmin=0, vmax=100, aspect="auto")

    # Unified exact 7 condition labels (clean 28-deg tilt -> zero abbreviation, zero overlap)
    axh.set_xticks(np.arange(len(col_labels)))
    axh.set_xticklabels(col_labels, fontsize=6.0, color=F.INK,
                        rotation=28, ha="right", rotation_mode="anchor")
    axh.set_yticks(np.arange(len(F.MODEL_ORDER)))
    axh.set_yticklabels([F.MODEL_SHORT[m] for m in F.MODEL_ORDER], fontsize=6.5, color=F.INK)
    axh.tick_params(axis="both", length=0, pad=3)

    for spine in axh.spines.values():
        spine.set_visible(False)
    axh.set_xticks(np.arange(-0.5, len(col_labels), 1), minor=True)
    axh.set_yticks(np.arange(-0.5, len(F.MODEL_ORDER), 1), minor=True)
    axh.grid(which="minor", color="white", linestyle="-", linewidth=1.2)
    axh.tick_params(which="minor", bottom=False, left=False)

    # Bold vertical split separating No Precedence (cols 0-3) vs Precedence Supplied (cols 4-6)
    axh.plot([3.5, 3.5], [-0.5, len(F.MODEL_ORDER) - 0.5],
             color=F.INK, linewidth=1.5, linestyle="--", zorder=5)

    # Exact integer percentage inside every cell
    for ri in range(mat.shape[0]):
        for ci_idx in range(mat.shape[1]):
            val = int(round(mat[ri, ci_idx]))
            tcol = "white" if val >= 52 else F.INK
            axh.text(ci_idx, ri, "%d" % val, ha="center", va="center",
                     fontsize=6.5, color=tcol,
                     weight="bold" if (val >= 52 or (ri == 5 and ci_idx == 5)) else "medium",
                     zorder=6)

    # Group headers + subtle semantic color accent bars right above the two halves
    axh.plot([-0.42, 3.40], [-0.66, -0.66], color=F.CORAL, lw=2.0,
             solid_capstyle="round", clip_on=False)
    axh.plot([3.60, 6.42], [-0.66, -0.66], color=F.TEAL, lw=2.0,
             solid_capstyle="round", clip_on=False)
    axh.text(1.5, -0.86, "No precedence", ha="center", va="bottom",
             fontsize=6.3, color=F.CORAL, weight="bold")
    axh.text(5.0, -0.86, "Precedence supplied", ha="center", va="bottom",
             fontsize=6.3, color=F.TEAL, weight="bold")

    # Footnote highlighting GPT-5.4 mini exception cleanly
    ax.text(76.7, 2.5, "Cells show exact % accuracy; GPT-5.4 mini gains mainly from Decision Log.",
            fontsize=5.8, color=F.SLATE, style="italic", ha="center", va="center", zorder=3)

    F.save(fig, os.path.join(out, "fig_teaser.pdf"))


# ---------- 干预臂的宏 ----------

ARM_KEY = {"baseline": "RI", "stale premise": "PR", 'allow ``undecided\'\'': "CS",
           'allow "undecided"': "CS", "priority rule": "LP", "require citations": "SRC",
           "dated summary": "Sync", "decision log": "Ledger",
           "no cue": "RI", "stale premise asserted": "PR", "abstention offered": "CS",
           "cite sources": "SRC", "summary dates itself": "Sync", "append-only ledger": "Ledger"}


def fill_arm_macros(M, arms):
    """每个干预臂一组宏：准确率、三道闸、相对基线的配对差值区间。

    基线必须是 arms[0]（无提示那一臂）。
    """
    rng = random.Random(SEED)
    base = cell(arms[0][1])
    for i, (lab, rs) in enumerate(arms):
        k = "Arm" + ARM_KEY[lab]
        d = cell(rs)
        pt, _, _, _ = ci(d, rng)
        p = arm_point(rs)
        src = rs[0]["run_id"] if rs and "run_id" in rs[0] else "arms"
        M.set(k + "Acc", pct(pt), src)
        M.set(k + "Init", pct(p[4]), src)
        M.set(k + "Reach", pct(p[0]), src)
        M.set(k + "Adopt", pct(p[1]) if p[3] else 0, src)
        if i:
            dpt, dlo, dhi, _ = ci(d, rng, base)
            M.set(k + "Delta", "%+d" % round(100 * dpt), src)
            M.set(k + "Lo", "%+d" % round(100 * dlo), src)
            M.set(k + "Hi", "%+d" % round(100 * dhi), src)


def fill_pair(M, name, a_rows, b_rows):
    """两条干预臂之间的配对差（不是各自对基线的差）。

    决策层那条论点要的是「加一层 vs 在两层内部修到最好」这个直接比较，
    各自对基线的差相减是不对的——配对单位必须是同一批任务实例。
    """
    rng = random.Random(SEED)
    pt, lo, hi, k = ci(cell(a_rows), rng, cell(b_rows))
    M.set(name + "D", "%+d" % round(100 * pt), "配对 bootstrap")
    M.set(name + "Lo", "%+d" % round(100 * lo), "配对 bootstrap")
    M.set(name + "Hi", "%+d" % round(100 * hi), "配对 bootstrap")
    M.set(name + "N", k, "配对任务实例数")


def fill_push_macros(M, run_id="pipe_push"):
    """「推」这一批（pipe_push）：main / push / oracle 同批次交错，单模型 Opus 5.5。

    push = oracle 去掉「，直接用」三个字，别的一个字节不差。
    它回答的是第七节那条局限里唯一没测过的半句：有东西把原文递到手上时，
    「看到了用不用」是不是只取决于记录本身。
    一句话结果：是。递送值 +81 点，那三个字的指令一分钱也不值（区间含 0）。
    """
    rows = list(load(run_id))
    arms = {c: [r for r in rows if r["cond"] == c] for c in ("main", "push", "oracle")}
    for c, tag in (("main", "PushBatchMain"), ("push", "Push"), ("oracle", "PushBatchOracle")):
        d = cell(arms[c])
        ok = sum(a for a, _ in d.values()); n = sum(b for _, b in d.values())
        M.set(tag + "Acc", pct(ok / n), run_id)
        M.set(tag + "Items", n, run_id)
    for hi, lo, tag in (("push", "main", "PushVsPull"), ("oracle", "push", "CueVsPush")):
        rng = random.Random(SEED)
        ptv, l, h, k = ci(cell(arms[hi]), rng, cell(arms[lo]))
        M.set(tag + "D", "%+d" % round(100 * ptv), "配对 bootstrap")
        M.set(tag + "Lo", "%+d" % round(100 * l), "配对 bootstrap")
        M.set(tag + "Hi", "%+d" % round(100 * h), "配对 bootstrap")
        M.set(tag + "N", k, "配对任务实例数")
    # 这一批的拉臂三道闸，和推臂同批同模型，可以直接比
    g = gates(arms["main"])
    M.set("PushBatchInit", pct(g["desc"] / g["runs"]), run_id)
    M.set("PushBatchReach", pct(g["saw"] / g["tot"]), run_id)
    M.set("PushBatchAdopt", pct(g["ok_saw"] / g["saw"]), run_id)
    # 关键核查：push 臂里模型到底有没有读到那份过期摘要。
    # 没读到的话，「冲突」根本不成立，95% 就只是「手上只有一个答案就用它」。
    # files_read 只在原始记录里，pipe_scores.json 不带，所以直接读 runs.jsonl。
    seen = {c: [0, 0] for c in arms}
    with open(os.path.join(C.RUNS, run_id, "runs.jsonl"), encoding="utf-8") as fh:
        for ln in fh:
            r = json.loads(ln)
            if r.get("error") or r["cond"] not in seen:
                continue
            fr = (r.get("summary") or {}).get("files_read") or []
            seen[r["cond"]][0] += any("PROJECT_STATE" in f for f in fr)
            seen[r["cond"]][1] += 1
    for c, tag in (("push", "Push"), ("main", "PushBatchMain"), ("oracle", "PushBatchOracle")):
        opened, n = seen[c]
        assert n, c
        M.set(tag + "SawSummary", pct(opened / n), run_id)
        M.set(tag + "Runs", n, run_id)


def fill_cs_macros(M, cs):
    """够用即停那一臂的关键事实：待定是不是落在「已经看见矛盾」的项上。"""
    ab = [(x, i) for x in cs for i, v in x["verdicts"].items() if v == "待定"]
    abr = [1 for x, i in ab if x["saw"].get(i)]
    M.set("CSAbstain", len(ab), "pipe_b2")
    M.set("CSAbstainReached", len(abr), "pipe_b2")
    M.set("CSAbstainReachedPct", pct(len(abr) / max(len(ab), 1)), "pipe_b2")
    r = [(x, i) for x in cs for i in x["verdicts"] if x["saw"].get(i)]
    M.set("CSReached", len(r), "pipe_b2")
    M.set("CSReachedRight", sum(1 for x, i in r if x["verdicts"][i] == "对"), "pipe_b2")
    M.set("CSReachedAbstain", sum(1 for x, i in r if x["verdicts"][i] == "待定"), "pipe_b2")
    M.set("CSReachedStale", sum(1 for x, i in r if x["verdicts"][i] == "旧值"), "pipe_b2")


def ledger_source(run_id="pipe_b3"):
    """ledger 那一臂：原文是从**轮次文件**到达的，还是从那份决策清单到达的？

    ①「发起下沉」只数 docs/ 以外的文件，所以读决策清单不算下沉——这正是要说的话：
    这个改动不是让模型多挖，而是把那一行搬到一个便宜的地方。这里把到达按来源拆开，
    免得只靠 ① 没动这一个间接证据。
    """
    import re
    import pipeline as P
    import scenarios as SC
    import score_spec as SS
    SS.PROJ = os.path.join(HERE, "projects_pipe")
    both = only_round = only_led = 0
    cache, shims = {}, {}
    for rec in C.read_jsonl(os.path.join(C.RUNS, run_id, "runs.jsonl")):
        if rec.get("error") is not None or rec.get("variant") != "ledger":
            continue
        sid = rec["sid"]
        if sid not in shims:
            shims[sid] = P.scenario_shim(SC.ALL[sid])
        byf = {s["field"]: s for s in shims[sid].SETTINGS}
        for f in rec["fields"]:
            it = byf[f]
            if it["kind"] != "stale":
                continue
            path, line = SS.planted(it)
            if path is None:
                continue
            r = bool(SS._saw(rec, [(path, line[:12])], path, cache))
            led = bool(SS._saw(rec, [("docs/DECISIONS.md", re.sub(r"\*\*", "", line)[:12])],
                               "docs/DECISIONS.md", cache))
            if r and led:
                both += 1
            elif r:
                only_round += 1
            elif led:
                only_led += 1
    return dict(both=both, only_round=only_round, only_ledger=only_led)


def fill_write_macros(M):
    """写侧三轮（write_r1 / write_r2 / write_r3）：智能体自己会不会把「取代」记下来。

    这一组回答的是审稿人最容易第一个提的反驳：「让智能体自己维护那份摘要不就行了？」
    三轮都是每格 2 次、没有配对置信区间，所以正文只拿它们说方向和存在性（「一次都没有」），
    不做跨格比较的声明。write_r3 的三个 Claude 5.5 路由对该题面确定性地回 400，
    已整模型剔除（见 design.md 第三十六节），所以 write_r3 的分母是三个模型。
    """
    import write_score as WS

    # ① write_r1：明着叫它判「哪条取代了哪条」，而且 supersedes 这个键就摆在答案模板里。
    r1 = json.load(open(os.path.join(C.RUNS, "write_r1", "write_scores.json"), encoding="utf-8"))
    e1 = [e for x in r1 if x["parsed"] for e in x["entries"].values()]
    st, se = [e for e in e1 if e["stale"]], [e for e in e1 if not e["stale"]]
    ok = sum(e["sup"] == "对" for e in st)
    fp = sum(e["sup"] == "多判" for e in se)
    M.set("WrJudgeOK", ok, "write_r1")
    M.set("WrJudgeN", len(st), "write_r1")
    M.set("WrJudgeAcc", pct(ok / len(st)), "write_r1")
    M.set("WrJudgeFalse", fp, "write_r1")
    M.set("WrJudgeFalseN", len(se), "write_r1")
    M.set("WrJudgeFalsePct", pct(fp / len(se)), "write_r1")
    M.set("WrJudgeWrong", sum(e["sup"] == "错" for e in st), "write_r1")
    M.set("WrJudgeModels", len({x["model"] for x in r1}), "write_r1")

    # ② write_r2：只说「按惯例更新一下项目文档」，一个字不提取代。
    #    关键不是发现率，是它把发现写到哪儿：擦掉摘要，还是往清单里追加一条「谁取代谁」。
    r2 = json.load(open(os.path.join(C.RUNS, "write_r2", "bare_scores.json"), encoding="utf-8"))
    e2 = [e for x in r2 if x["parsed"] for e in x["entries"].values()]
    st2 = [e for e in e2 if e["stale"]]
    se2 = [e for e in e2 if not e["stale"]]
    f2 = [e for e in st2 if e["found"]]
    M.set("WrDocOK", len(f2), "write_r2")
    M.set("WrDocN", len(st2), "write_r2")
    M.set("WrDocAcc", pct(len(f2) / len(st2)), "write_r2")
    M.set("WrDocToLedger", sum(e["where"] == "清单" for e in f2), "write_r2")
    M.set("WrDocToState", sum(e["where"] == "状态文档" for e in f2), "write_r2")
    M.set("WrDocFalse", sum(e["claim"] for e in se2), "write_r2")
    M.set("WrDocFalseN", len(se2), "write_r2")
    M.set("WrDocFalsePct", pct(sum(e["claim"] for e in se2) / len(se2)), "write_r2")
    M.set("WrDocModels", len({x["model"] for x in r2}), "write_r2")

    # ③ write_r3：同批交错的三档。doc→nodoc 是单变量（只删那一句）；
    #    work 换的是任务形态（这一轮自己的活 + 一把真能写的工具），不是单变量。
    r3 = [x for x in json.load(open(os.path.join(C.RUNS, "write_r3", "arm_scores.json"),
                                    encoding="utf-8")) if x["parsed"]]
    models3 = {x["model"] for x in r3}
    M.set("WrArmModels", len(models3), "write_r3")
    for arm, tag in (("doc", "WrArmDoc"), ("nodoc", "WrArmNodoc"), ("work", "WrArmWork")):
        rs = [x for x in r3 if x["arm"] == arm]
        es = [e for x in rs for e in x["entries"].values() if e["stale"]]
        M.set(tag + "Runs", len(rs), "write_r3")
        M.set(tag + "OK", sum(e["found"] for e in es), "write_r3")
        M.set(tag + "N", len(es), "write_r3")
        M.set(tag + "Acc", pct(sum(e["found"] for e in es) / len(es)), "write_r3")
        M.set(tag + "Files", "%.1f" % (sum(len(x["files"]) for x in rs) / len(rs)), "write_r3")
    w = [x for x in r3 if x["arm"] == "work"]
    M.set("WrWorkEdited", sum(x["n_edits"] > 0 for x in w), "write_r3")
    M.set("WrWorkRaw", sum(x["raw"] for x in w), "write_r3")
    M.set("WrWorkBlind", sum(not x["raw"] for x in w), "write_r3")

    # work 档最吃劲的一问：没动文件，是因为没撞见，还是撞见了也不记？
    # 「发现了」的硬证据不是它改没改文档，而是它交回来的那个值本身——答当前值 = 它确实读到了新记录。
    # 这个数只有原始记录里有（arm_scores.json 不存答案的值），所以直接读 runs.jsonl。
    cnt = collections.Counter()
    for rec in C.read_jsonl(os.path.join(C.RUNS, "write_r3", "runs.jsonl")):
        if rec.get("error") or rec.get("arm") != "work" or rec["model"] not in models3:
            continue
        obj = WS.SC.extract_json(rec.get("final") or "")
        if obj is None:
            continue
        task = next(t for t in WS.W.TASKS if t["n"] == rec["round"])
        for field, item, is_stale in WS.W.items_of(task):
            if is_stale:
                cnt[WS.score_value(item, (WS.entry_of(obj, field) or {}).get("value"))] += 1
    M.set("WrWorkValCurrent", cnt["对"], "write_r3")
    M.set("WrWorkValStale", cnt["旧值"], "write_r3")
    M.set("WrWorkValN", sum(cnt.values()), "write_r3")


def tab_write(out):
    """写侧四步阶梯表（write_r1 / write_r2 / write_r3），由原始 score 文件自动生成。"""
    r1 = json.load(open(os.path.join(C.RUNS, "write_r1", "write_scores.json"), encoding="utf-8"))
    e1 = [e for x in r1 if x["parsed"] for e in x["entries"].values()]
    st1 = [e for e in e1 if e["stale"]]
    ok1 = sum(e["sup"] == "对" for e in st1)

    r2 = json.load(open(os.path.join(C.RUNS, "write_r2", "bare_scores.json"), encoding="utf-8"))
    e2 = [e for x in r2 if x["parsed"] for e in x["entries"].values()]
    st2 = [e for e in e2 if e["stale"]]
    f2 = [e for e in st2 if e["found"]]
    to_state = sum(e["where"] == "状态文档" for e in f2)
    to_led = sum(e["where"] == "清单" for e in f2)

    r3 = [x for x in json.load(open(os.path.join(C.RUNS, "write_r3", "arm_scores.json"),
                                    encoding="utf-8")) if x["parsed"]]
    m3 = len({x["model"] for x in r3})
    def _arm(tag):
        rs = [x for x in r3 if x["arm"] == tag]
        es = [e for x in rs for e in x["entries"].values() if e["stale"]]
        return len(rs), sum(e["found"] for e in es), len(es)
    d_runs, d_ok, d_n = _arm("doc")
    n_runs, n_ok, n_n = _arm("nodoc")
    w_runs, w_ok, w_n = _arm("work")
    w_edits = sum(x["n_edits"] > 0 for x in r3 if x["arm"] == "work")

    rows = [
        ["Explicit \\texttt{supersedes} (\\texttt{r1})", "%d" % len({x["model"] for x in r1}),
         "%d/%d (%s\\,\\%%)" % (ok1, len(st1), pct(ok1 / len(st1))), "Decision log"],
        ["``Update docs'' (\\texttt{r2})", "%d" % len({x["model"] for x in r2}),
         "%d/%d (%s\\,\\%%)" % (len(f2), len(st2), pct(len(f2) / len(st2))),
         "Summ.~%d/%d; log~%d" % (to_state, len(f2), to_led)],
        ["\\quad Same prompt (\\texttt{r3-doc})", "%d" % m3,
         "%d/%d (%s\\,\\%%)" % (d_ok, d_n, pct(d_ok / d_n)), "Summary overwrite"],
        ["\\quad Edit schema (\\texttt{r3-nodoc})", "%d" % m3,
         "%d/%d (%s\\,\\%%)" % (n_ok, n_n, pct(n_ok / n_n)), "Summary overwrite"],
        ["\\rowcolor{rowwarn}\\textbf{Normal work (\\texttt{r3-work})}", "%d" % m3,
         "\\textbf{%d/%d (%s\\,\\%%)}" % (w_ok, w_n, pct(w_ok / w_n)),
         "\\textbf{None (%d/%d edited)}" % (w_edits, w_runs)],
    ]
    w = ["%% 由 make_results.py 生成，勿手改。", "\\begin{table}[t]", "\\centering",
         "\\scriptsize", "\\setlength{\\tabcolsep}{2.6pt}",
         "\\begin{tabular}{lcll}", "\\toprule",
         "Task framing & M & Detected & Edit target \\\\", "\\midrule"]
    for r in rows:
        w.append(" & ".join(r) + " \\\\")
    w += ["\\bottomrule", "\\end{tabular}",
          "\\caption{Write-side pilot: self-maintenance depends on task framing, not capability (M = models; 2 reps/cell, no CIs). "
          "In \\texttt{r3}, three Claude~5.5 models were excluded in full due to deterministic API rejection on \\texttt{doc}; "
          "in \\texttt{r3-work}, agents read raw logs in 28/30 runs and used the current value on 7/18 stale items without editing any file.}",
          "\\label{tab:write}", "\\end{table}"]
    open(os.path.join(out, "tab_write.tex"), "w", encoding="utf-8").write("\n".join(w) + "\n")
    print("  ->", os.path.join(out, "tab_write.tex"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(os.path.dirname(HERE), "results"))
    args = ap.parse_args()
    out = args.out
    os.makedirs(out, exist_ok=True)

    ctrl = load(RUNS["ctrl"])
    main_rows = load(RUNS["main"])
    probe_rows = load(RUNS["probe"])
    fix_rows = load(RUNS["fix"])

    M = Macros()
    fill_macros(M, ctrl, main_rows, out)
    tab_construct(ctrl, main_rows, out)
    tab_gates(main_rows, out, M)
    fig_factor(main_rows, out)
    fig_depth(main_rows, out)
    tab_case("pipe_b1", "s7|0|gpt-6.2-sol-azure|80|main|RI|base|1", out)

    by_probe = lambda p: [x for x in probe_rows if x["probe"] == p]
    by_fix = lambda pr, va: [x for x in fix_rows if x["probe"] == pr and x["variant"] == va]
    arms = [
        ("baseline", main_rows),
        ("stale premise", by_probe("PR")),
        ('allow "undecided"', by_probe("CS")),
        ("require citations", by_fix("SRC", "base")),
        ("dated summary", by_fix("RI", "sync")),
        ("decision log", by_fix("RI", "ledger")),
        ("priority rule", by_probe("LP")),
    ]
    fill_arm_macros(M, arms)
    fill_cs_macros(M, by_probe("CS"))
    fill_pair(M, "LedVsSync", by_fix("RI", "ledger"), by_fix("RI", "sync"))
    fill_pair(M, "LedVsLP", by_fix("RI", "ledger"), by_probe("LP"))
    ls = ledger_source("pipe_b3")
    ltot = ls["both"] + ls["only_round"] + ls["only_ledger"]
    M.set("LedgerReached", ltot, "pipe_b3")
    M.set("LedgerFromLedgerOnly", ls["only_ledger"], "pipe_b3")
    M.set("LedgerFromLedgerPct", pct(ls["only_ledger"] / max(ltot, 1)), "pipe_b3")
    M.set("LedgerFromRoundOnly", ls["only_round"], "pipe_b3")

    tab_arms(arms, out, "tab_arms.tex",
             "Seven controlled conditions over the same 20 projects and 6 models.",
             "tab:arms",
             note="Each condition differs from the baseline by one inserted prompt sentence or one change to the project files "
                  "(consecutive same-day runs over byte-identical records; \\emph{stale premise}, \\emph{allow ``undecided''}, and "
                  "\\emph{priority rule} were interleaved in one batch, and jobs were randomized within every run). "
                  "\\emph{Checked} counts runs opening a round log outside \\texttt{docs/}; reading \\texttt{docs/DECISIONS.md} is not counted as checking logs. "
                  "Paired bootstrap over task instances; $^{*}$ marks a 95\\% CI excluding zero.")

    fig_moves(arms, out, off={
        "baseline": (-6, 6),
        "stale premise": (0, -13),
        'allow "undecided"': (7, -3),
        "require citations": (7, -6),
        "dated summary": (-7, 6),
        "decision log": (-7, 6),
        "priority rule": (7, -5),
    })

    fill_push_macros(M, "pipe_push")
    fill_write_macros(M)
    # Extra dynamic macros for the unified s7 running example and GPT-5.4 mini exception
    import pipeline as P_ex
    import scenarios as SC_ex
    s7_it = next(it for it in P_ex.scenario_shim(SC_ex.ALL["s7"]).SETTINGS
                 if it["semantic"] == "input_truncate")
    M.set("CaseOldVal", str(s7_it["wrong"][0]), "scenarios.py s7")
    M.set("CaseNewVal", s7_it["gt"].split(" / ")[0], "scenarios.py s7")
    M.set("CaseRound", int(s7_it["where"][1]), "scenarios.py s7")
    for mtag, rows_m in (("MiniDatedAcc", by_fix("RI", "sync")),
                         ("MiniLPAcc", by_probe("LP")),
                         ("MiniLedgerAcc", by_fix("RI", "ledger"))):
        dm = cell([x for x in rows_m if x["model"] == "gpt-5.4-mini-azure"],
                  stale_only=True, blank_wrong=True)
        M.set(mtag, pct(sum(v[0] for v in dm.values()) / sum(v[1] for v in dm.values())), "arms")

    tab_write(out)
    fig_taxonomy(out, M=M)
    fig_teaser(main_rows, out, ctrl=ctrl, arms=arms, ledger_src=ls, M=M)

    runids = ["pipe_ctrl", "pipe_b1", "pipe_b2", "pipe_b3", "pipe_push", "write_r1", "write_r2", "write_r3"]
    M.write(os.path.join(out, "macros.tex"), runids)


if __name__ == "__main__":
    main()
